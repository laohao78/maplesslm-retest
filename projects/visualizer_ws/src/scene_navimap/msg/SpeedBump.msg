# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
geometry_msgs/Point[] points
uint64[] laneIds
geometry_msgs/Point[] localPoints
uint64 junctionId
HistInfo[] histInfos
#
# Cap'n Proto struct definition:
# struct SpeedBump {
#     id @0 :UInt64;
#     points @1 :List(Geo.Point);
#     laneIds @2 :List(UInt64);
#     localPoints @3 :List(Geo.Point);
#     junctionId @4 :UInt64;
#     histInfos @5 :List(StdHeader.HistInfo);
# }
