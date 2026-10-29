# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
float32 width
uint8 color
uint8 type
uint8 style
float32 confidence
geometry_msgs/Point[] points
geometry_msgs/Point[] localPoints
HistInfo[] histInfos
#
# Cap'n Proto struct definition:
# struct LineSegment {
#     id @0 :UInt64;
#     width @1 :Float32;
#     color @2 :UInt8;
#     type @3 :UInt8;
#     style @4 :UInt8;
#     confidence @5 :Float32;
#     points @6 :List(Geo.Point);
#     localPoints @7 :List(Geo.Point);
#     histInfos @8 :List(StdHeader.HistInfo);
# }
