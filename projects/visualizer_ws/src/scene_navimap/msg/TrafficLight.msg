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
int16 countdown
TrafficSignal[] signals
uint64[] laneIdVector
HistInfo[] histInfos
uint64 junctionId
NodeIDType nodeID
#
# Cap'n Proto struct definition:
# struct TrafficLight {
#     id @0 :UInt64;
#     centroid @1 :Geo.Point;
#     quaternion @2 :Geo.Quaternion;
#     length @3 :Float32;
#     width @4 :Float32;
#     height @5 :Float32;
#     detectionStatus @6  :UInt8;
#     confidence @7 :Float32;
#     laneId @8 :UInt64;
#
#     countdown @9 :Int16;
#     signals @10 :List(TrafficSignal);
#     laneIdVector @11 :List(UInt64);
#
#     histInfos @12 :List(StdHeader.HistInfo);
#     junctionId @13 :UInt64;
#     nodeID @14 :SDMap.NodeIDType;
# }