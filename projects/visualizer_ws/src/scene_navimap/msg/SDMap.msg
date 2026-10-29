# Auto-generated from admap.capnp
MapHeader mapHeader
Link[] links
LinkNode[] startLinkNodes
LinkNode[] endLinkNodes
NavPathInfo navPathInfo
LocalizationInfo locInfo
uint64 pathID
int32 allLength
#
# Cap'n Proto struct definition:
# struct SDMap {
#     mapHeader @0 :Header.MapHeader;
#     links @1 :List(Link);
#     startLinkNodes @2 :List(LinkNode);
#     endLinkNodes @3 :List(LinkNode);
#     navPathInfo @4 :NavPathInfo;
#     locInfo @5 :LocalizationInfo;
#     pathID @6 :UInt64;
#     allLength @7 :Int32;
# }
