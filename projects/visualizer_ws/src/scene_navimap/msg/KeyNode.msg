# Auto-generated from scenenavimap.capnp
uint8 refPointType
float64 distance
uint64 navEnterLinkId
float64 navEnterLinkHeading
uint64 navOutLinkId
float64 navOutLinkHeading
uint64[] otherEnterLinkIds
float64[] otherEnterLinkHeadings
uint64[] otherOutLinkIds
float64[] otherOutLinkHeadings
NodeIDType nodeId
geometry_msgs/Point position
#
# Cap'n Proto struct definition:
# struct KeyNode {
#     refPointType @0 :UInt8;
#     distance @1 :Float64;
#     navEnterLinkId @2 :UInt64;
#     navEnterLinkHeading @3 :Float64;
#     navOutLinkId @4 :UInt64;
#     navOutLinkHeading @5 :Float64;
#     otherEnterLinkIds @6 :List(UInt64);
#     otherEnterLinkHeadings @7 :List(Float64);
#     otherOutLinkIds @8 :List(UInt64);
#     otherOutLinkHeadings @9 :List(Float64);
#     nodeId @10 :SdMap.NodeIDType;
#     position @11 :Geo.Point;
# }
