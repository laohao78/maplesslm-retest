#!/usr/bin/env python3
"""从 rsclbag 的 scene_navi_map JSON 流里，逐帧抽出"自车上下文"表。

用法：
  rscl_channel echo -b <bag> /maplesslm/scene_navi_map 2>/dev/null \
    | python3 -I scripts/retest/extract_lane_context.py > ctx.csv

输出列（逗号分隔，无引号）：
  t_ns           roadStructure.mapHeader.timestampNs
  lon lat yaw    vehicleState.lla.x / .y / .yaw（lon 在前）
  mapType        MapType 枚举（0未知 1 HD 3 SD 5 OL 8 LD）
  mapQuality     roadStructure.mapQuality
  curLaneId      vehicleState.curLaneId（0 = 无）
  section_id     curLaneId 所属 section 的 id（找不到为空）
  section_type   SectionType 枚举
  lane_type      Lane 的 laneType 枚举
  lane_turn      turnType 位掩码
  lane_len       车道长度 m
  left_line / right_line   左右线 id
  n_lane_lights  车道自带 trafficLightIds 个数
  lane_light_ids 车道自带的灯 id（| 分隔）
  lane_stop_ids  车道自带的停止线 id（| 分隔）
  bound_light_status  车道绑定的灯，形如 id:status/status（取 TrafficLight.signals[].status）
  n_lanes n_lights n_stoplines   本帧地图里三类要素总数
  n_lights_bound  本帧灯中 laneIdVector 或 laneId 非空的个数
"""
import json
import sys


# rscl_channel echo 会把自身的日志刷到 stdout（/tmp/logs 不可写时尤其密），
# 这些行会插在 JSON 里，解析前先按行剔掉。
NOISE = ("write /tmp/logs", "begin_time:", "end_time:", "topic:", "bag_path:")


def denoise(stream):
    for line in stream:
        if line.startswith(NOISE):
            continue
        yield line


def messages(lines):
    """从 rscl_channel echo 的文本流里切出一个个消息对象。

    每条消息是 "Header:\\n  stamp:...\\n\\n" 的文本块，接一个从行首 '{' 开始、
    到行首 '}' 结束的 pretty-print JSON。缩进的 '}' 都是内层对象，不会误判。
    """
    buf = ""
    for line in lines:
        stripped = line.rstrip()
        if not buf:
            if not line.startswith("{"):
                continue
            buf = line
        else:
            buf += line
        if stripped != "}":
            continue
        try:
            obj = json.JSONDecoder().raw_decode(buf)[0]
        except ValueError:
            if len(buf) > 8 << 20:  # 卡住了，丢掉到下一个对象起点
                buf = ""
            continue
        buf = ""
        yield obj


def status_of(tl):
    """一盏灯可能有多组信号，拼成 3/5 这样。"""
    return "/".join(str(s.get("status", -1)) for s in (tl.get("signals") or [])) or "-"


def main():
    out = sys.stdout.write
    out("t_ns,lon,lat,yaw,mapType,mapQuality,curLaneId,section_id,section_type,"
        "lane_type,lane_turn,lane_len,left_line,right_line,n_lane_lights,"
        "lane_light_ids,lane_stop_ids,bound_light_status,"
        "n_lanes,n_lights,n_stoplines,n_lights_bound\n")
    for msg in messages(denoise(sys.stdin)):
        rs = msg.get("roadStructure") or {}
        mh = rs.get("mapHeader") or {}
        vs = msg.get("vehicleState") or {}
        lla = vs.get("lla") or {}
        if "x" not in lla:
            continue
        lanes = rs.get("lanes") or []
        lights = rs.get("trafficLights") or []
        stops = rs.get("stopLines") or []
        cur = vs.get("curLaneId", 0) or 0

        light_by_id = {tl.get("id"): tl for tl in lights}
        lane = next((ln for ln in lanes if ln.get("id") == cur), None) if cur else None
        sec_id = sec_type = lane_type = turn = length = ""
        left_line = right_line = ""
        lane_lights = lane_stops = []
        bound = ""
        if lane is not None:
            lane_type = lane.get("laneType", "")
            turn = lane.get("turnType", "")
            length = lane.get("length", "")
            left_line = lane.get("leftLineId", "")
            right_line = lane.get("rightLineId", "")
            lane_lights = lane.get("trafficLightIds") or []
            lane_stops = lane.get("stopLineIds") or []
            sec = next((s for s in (rs.get("sections") or [])
                        if cur in (s.get("laneIds") or [])), None)
            if sec is not None:
                sec_id = sec.get("id", "")
                sec_type = sec.get("sectionType", "")
            bound = "|".join(
                "%d:%s" % (lid, status_of(light_by_id[lid]))
                for lid in lane_lights if lid in light_by_id)

        n_bound = sum(1 for tl in lights if tl.get("laneIdVector") or tl.get("laneId"))
        out("%d,%.7f,%.7f,%.4f,%d,%d,%d,%s,%s,%s,%s,%s,%s,%s,%d,%s,%s,%s,%d,%d,%d,%d\n" % (
            mh.get("timestampNs", 0), lla["x"], lla["y"], vs.get("yaw", 0.0),
            mh.get("mapType", -1), rs.get("mapQuality", -1), cur,
            sec_id, sec_type, lane_type, turn, length, left_line, right_line,
            len(lane_lights), "|".join(str(x) for x in lane_lights),
            "|".join(str(x) for x in lane_stops), bound,
            len(lanes), len(lights), len(stops), n_bound))


if __name__ == "__main__":
    main()
