# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
geometry_msgs/Point[] points
uint64[] laneIds
geometry_msgs/Point[] localPoints
HistInfo[] histInfos
uint64 junctionId
NodeIDType nodeID

#
# Cap'n Proto struct definition:
# struct StopLine {
#     id @0 :UInt64;
#     points @1 :List(Geo.Point);
#     laneIds @2 :List(UInt64);
#     localPoints @3 :List(Geo.Point);
#     histInfos @4 :List(StdHeader.HistInfo);
#     junctionId @5 :UInt64;
#     nodeID @6 :SDMap.NodeIDType;
#
# }
