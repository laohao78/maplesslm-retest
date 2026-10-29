# Auto-generated from admap.capnp
NodeIDType nodeID
geometry_msgs/Point position
uint8 crossFlag
bool trafficLightFlag
LinkIDType[] enterLinkIDs
LinkIDType[] outLinkIDs
#
# Cap'n Proto struct definition:
# struct LinkNode {
#     nodeID @0 :NodeIDType;
#     position @1 :Geo.Point;
#     crossFlag @2 :UInt8;
#     trafficLightFlag @3 :Bool;
#     enterLinkIDs @4 :List(LinkIDType);
#     outLinkIDs @5 :List(LinkIDType);
# }
