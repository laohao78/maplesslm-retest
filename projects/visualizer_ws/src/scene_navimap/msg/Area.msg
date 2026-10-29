# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
uint8 areaType
geometry_msgs/Point[] boundary
uint64[] laneIds
uint64 junctionId
HistInfo[] histInfos
#
# Cap'n Proto struct definition:
# struct Area {
#     id @0 :UInt64;
#     areaType @1 :UInt8;
#     boundary @2 :List(Geo.Point);
#     laneIds @3 :List(UInt64);
#     junctionId @4 :UInt64;
#     histInfos @5 :List(StdHeader.HistInfo);
# }