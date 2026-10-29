# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
geometry_msgs/Point centroid
geometry_msgs/Quaternion quaternion
float32 length
float32 width
float32 height
uint8 detectionStatus
float32 confidence
uint64 laneId
uint32 type
uint64[] laneIdVector
HistInfo[] histInfos
uint64 junctionId
#
# Cap'n Proto struct definition:
# struct TrafficSign {
#     id @0 :UInt64;
#     centroid @1 :Geo.Point;
#     quaternion @2 :Geo.Quaternion;
#     length @3 :Float32;
#     width @4 :Float32;
#     height @5 :Float32;
#     detectionStatus @6 :UInt8;
#     confidence @7 :Float32;
#     laneId @8 :UInt64;
#
#     type @9 :UInt32;
#     laneIdVector @10 :List(UInt64);
#
#     histInfos @11 :List(StdHeader.HistInfo);
#     junctionId @12 :UInt64;
# }