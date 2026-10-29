# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
uint8 type
ConnectionData[] laneConnections
ConnectionData[] sectionConnections
geometry_msgs/Point[] geometry
#
# Cap'n Proto struct definition:
# struct Junction {
#     id @0 :UInt64;
#     type @1 :UInt8;
#     laneConnections @2 :List(ConnectionData);
#     sectionConnections @3 :List(ConnectionData);
#     geometry @4 :List(Geo.Point);
# }
