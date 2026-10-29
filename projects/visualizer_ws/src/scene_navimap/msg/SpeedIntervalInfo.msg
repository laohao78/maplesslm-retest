# Auto-generated from L2_plus_local_msgs.capnp
# 区间限速值，单位m/s
float32 maxSpeed
float32 minSpeed
# 0: Unknown;
# 1: Persent;
# 2: Index;
# default = 0
uint8 offsetStyle
float32 startOffset
float32 endOffset
#
# Cap'n Proto struct definition:
# struct SpeedIntervalInfo {
# 区间限速值，单位m/s
#     maxSpeed @0 :Float32;
#     minSpeed @1 :Float32;
#
# 0: Unknown;
# 1: Persent;
# 2: Index;
# default = 0
#     offsetStyle @2  :UInt8;
#     startOffset @3  :Float32;
#     endOffset @4  :Float32;
# }
