# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
geometry_msgs/Point[] boundary
uint64[] laneIds
uint64 junctionId
HistInfo[] histInfos
#
# Cap'n Proto struct definition:
# struct Crosswalk {
#     id @0 :UInt64;
#     boundary @1 :List(Geo.Point);
#     laneIds @2 :List(UInt64);
#     junctionId @3 :UInt64;
#     histInfos @4 :List(StdHeader.HistInfo);
# }
