# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
uint8 detectionStatus
float32 confidence
uint64 laneId
geometry_msgs/Point bottomPoint
geometry_msgs/Point topPoint
uint8 type
HistInfo[] histInfos
#
# Cap'n Proto struct definition:
# struct Pole {
#     id @0 :UInt64;
#     detectionStatus @1 :UInt8;
#     confidence @2 :Float32;
#     laneId @3 :UInt64;
#
#     bottomPoint @4 :Geo.Point;
#     topPoint @5 :Geo.Point;
#
#     type @6 :UInt8;
#     histInfos @7 :List(StdHeader.HistInfo);
# }
