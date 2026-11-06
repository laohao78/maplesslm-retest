#!/usr/bin/env python3
"""通过 libad_bag_c 直接归并两个 rsclbag，避免 filter 多输入合并丢帧。"""

import argparse
import ctypes
import os


LIB_PATH = "/opt/senseauto_active/senseauto-rscl/lib/libad_bag_c.so"


class ReadedMessage(ctypes.Structure):
    _fields_ = [
        ("timestamp", ctypes.c_uint64),
        ("channel_name", ctypes.c_char * 256),
        ("message_buffer", ctypes.c_void_p),
        ("message_buffer_size", ctypes.c_size_t),
        ("cpp_impl", ctypes.c_void_p),
    ]


class BagReaderFlags(ctypes.Structure):
    _fields_ = [
        ("compress_mode", ctypes.c_char * 32),
        ("time_mode", ctypes.c_char * 128),
        ("gmt_offset_sec", ctypes.c_int32),
    ]


class BagWriterFlags(ctypes.Structure):
    _fields_ = [("compress_mode", ctypes.c_uint8), ("gmt_offset_sec", ctypes.c_int32)]


class ChannelInfo(ctypes.Structure):
    _fields_ = [
        ("channel_name", ctypes.c_char_p),
        ("write_channel_name", ctypes.c_char_p),
        ("type", ctypes.c_char_p),
        ("descriptor", ctypes.c_char_p),
        ("descriptor_size", ctypes.c_size_t),
    ]


def load_library():
    lib = ctypes.CDLL(LIB_PATH)
    lib.BagReaderAttribute_Create.restype = ctypes.c_void_p
    lib.BagReaderAttribute_Destroy.argtypes = [ctypes.c_void_p]
    lib.BagReaderAttribute_AddExcludedChannel.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.BagReaderAttribute_AddIncludedChannel.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.BagReader_Create.argtypes = [ctypes.c_char_p]
    lib.BagReader_Create.restype = ctypes.c_void_p
    lib.BagReader_CreateWithAttribute.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
    lib.BagReader_CreateWithAttribute.restype = ctypes.c_void_p
    lib.BagReader_Destroy.argtypes = [ctypes.c_void_p]
    lib.BagReader_IsValid.argtypes = [ctypes.c_void_p]
    lib.BagReader_IsValid.restype = ctypes.c_bool
    lib.BagReader_GetBagFlags.argtypes = [ctypes.c_void_p]
    lib.BagReader_GetBagFlags.restype = BagReaderFlags
    lib.BagReader_GetMessageType.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.BagReader_GetMessageType.restype = ctypes.c_void_p
    lib.BagReader_GetDescriptor.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t)]
    lib.BagReader_GetDescriptor.restype = ctypes.c_void_p
    lib.BagReader_ReadNextMessage.argtypes = [ctypes.c_void_p, ctypes.POINTER(ReadedMessage)]
    lib.BagReader_ReadNextMessage.restype = ctypes.c_bool
    lib.ReadedMessage_Create.restype = ctypes.POINTER(ReadedMessage)
    lib.ReadedMessage_Destroy.argtypes = [ctypes.POINTER(ReadedMessage)]
    lib.BagWriterAttribute_Create.restype = ctypes.c_void_p
    lib.BagWriterAttribute_Destroy.argtypes = [ctypes.c_void_p]
    lib.BagWriterAttribute_SetFlags.argtypes = [ctypes.c_void_p, BagWriterFlags]
    lib.BagWriter_Create.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
    lib.BagWriter_Create.restype = ctypes.c_void_p
    lib.BagWriter_Destroy.argtypes = [ctypes.c_void_p]
    lib.BagWriter_AddSerializedMessage.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint64,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.POINTER(ChannelInfo),
    ]
    lib.BagWriter_AddSerializedMessage.restype = ctypes.c_bool
    lib.BagWriter_Close.argtypes = [ctypes.c_void_p]
    lib.BagWriter_SetSimTime.argtypes = [ctypes.c_void_p, ctypes.c_bool]
    lib.Free.argtypes = [ctypes.c_void_p]
    return lib


def open_reader(lib, path, excluded, included):
    attr = lib.BagReaderAttribute_Create()
    try:
        for channel in excluded:
            lib.BagReaderAttribute_AddExcludedChannel(attr, channel.encode())
        for channel in included:
            lib.BagReaderAttribute_AddIncludedChannel(attr, channel.encode())
        reader = lib.BagReader_CreateWithAttribute(os.path.abspath(path).encode(), attr)
    finally:
        lib.BagReaderAttribute_Destroy(attr)
    if not reader or not lib.BagReader_IsValid(reader):
        raise RuntimeError("无法读取 bag: " + path)
    return reader


def channel_info(lib, reader, channel, cache):
    if channel in cache:
        return cache[channel]
    type_ptr = lib.BagReader_GetMessageType(reader, channel)
    if not type_ptr:
        raise RuntimeError("读不到消息类型: " + channel.decode())
    msg_type = ctypes.string_at(type_ptr)
    lib.Free(type_ptr)
    size = ctypes.c_size_t()
    descriptor_ptr = lib.BagReader_GetDescriptor(reader, channel, ctypes.byref(size))
    descriptor = ctypes.string_at(descriptor_ptr, size.value) if descriptor_ptr else b""
    if descriptor_ptr:
        lib.Free(descriptor_ptr)
    info = ChannelInfo(channel, channel, msg_type, descriptor, len(descriptor))
    cache[channel] = info
    return info


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("main_bag")
    parser.add_argument("secondary_bag")
    parser.add_argument("output_basename")
    parser.add_argument("--main-exclude", nargs="*", default=[])
    parser.add_argument("--secondary-include", nargs="*", default=[])
    args = parser.parse_args()

    lib = load_library()
    readers = []
    messages = []
    writer = None
    counts = [0, 0]
    try:
        readers = [
            open_reader(lib, args.main_bag, args.main_exclude, []),
            open_reader(lib, args.secondary_bag, [], args.secondary_include),
        ]
        messages = [lib.ReadedMessage_Create(), lib.ReadedMessage_Create()]
        flags = lib.BagReader_GetBagFlags(readers[0])
        attr = lib.BagWriterAttribute_Create()
        try:
            compress = 1 if flags.compress_mode == b"lz4" else 0
            lib.BagWriterAttribute_SetFlags(attr, BagWriterFlags(compress, flags.gmt_offset_sec))
            writer = lib.BagWriter_Create(os.path.abspath(args.output_basename).encode(), attr)
        finally:
            lib.BagWriterAttribute_Destroy(attr)
        if not writer:
            raise RuntimeError("无法创建输出 bag")
        lib.BagWriter_SetSimTime(writer, False)

        available = [lib.BagReader_ReadNextMessage(readers[i], messages[i]) for i in range(2)]
        caches = [{}, {}]
        while any(available):
            if not available[1]:
                index = 0
            elif not available[0]:
                index = 1
            else:
                index = 0 if messages[0].contents.timestamp <= messages[1].contents.timestamp else 1
            msg = messages[index].contents
            info = channel_info(lib, readers[index], msg.channel_name, caches[index])
            ok = lib.BagWriter_AddSerializedMessage(
                writer, msg.timestamp, msg.message_buffer, msg.message_buffer_size, ctypes.byref(info)
            )
            if not ok:
                raise RuntimeError("写入消息失败: " + msg.channel_name.decode())
            counts[index] += 1
            available[index] = lib.BagReader_ReadNextMessage(readers[index], messages[index])
        lib.BagWriter_Close(writer)
    finally:
        if writer:
            lib.BagWriter_Destroy(writer)
        for message in messages:
            if message:
                lib.ReadedMessage_Destroy(message)
        for reader in readers:
            if reader:
                lib.BagReader_Destroy(reader)

    output = os.path.abspath(args.output_basename) + ".00000.rsclbag"
    print("输出:", output)
    print("主包写入 %d 条，第二包写入 %d 条" % tuple(counts))


if __name__ == "__main__":
    main()
