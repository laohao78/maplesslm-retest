# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
uint64 fromLaneId
uint64 toLaneId
uint8 linkType
geometry_msgs/Point[] refPoints
geometry_msgs/Point[] refLocalPoints
#
# Cap'n Proto struct definition:
# struct LaneLink {
#     id @0 :UInt64;
#     fromLaneId @1 :UInt64;
#     toLaneId @2 :UInt64;
#     linkType @3 :UInt8;
#
#     refPoints @4 :List(Geo.Point);
#     refLocalPoints @5 :List(Geo.Point);
# }
