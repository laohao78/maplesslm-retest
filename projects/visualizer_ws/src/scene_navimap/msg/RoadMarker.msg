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
uint8 color
string semantic
geometry_msgs/Point centroidLocal
geometry_msgs/Quaternion quaternionLocal
HistInfo[] histInfos
#
# Cap'n Proto struct definition:
# struct RoadMarker {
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
#     color @10 :UInt8;
#     semantic @11 :Text;
#     centroidLocal @12 :Geo.Point;
#     quaternionLocal @13 :Geo.Quaternion;
#     histInfos @14 :List(StdHeader.HistInfo);
# }
