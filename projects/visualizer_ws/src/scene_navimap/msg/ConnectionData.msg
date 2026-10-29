# Auto-generated from L2_plus_local_msgs.capnp
uint8 type
uint64 incomeID
uint64 outgoingID
geometry_msgs/Point incomeNode
geometry_msgs/Point outgoingNode
uint64[] connectedIDs
#
# Cap'n Proto struct definition:
# struct ConnectionData {
#     type @0 :UInt8;
#     incomeID @1 :UInt64;
#     outgoingID @2 :UInt64;
#     incomeNode @3 :Geo.Point;
#     outgoingNode @4 :Geo.Point;
#     connectedIDs @5 :List(UInt64);
# }
