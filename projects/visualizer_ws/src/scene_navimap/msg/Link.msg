# Auto-generated from admap.capnp
LinkIDType linkID
uint8 laneNumSum
uint8 laneNumS2E
uint8 laneNumE2S
uint8 linkDirection
uint8 speedLimitS2E
uint8 speedLimitE2S
uint8 speedClassType
int16 startAngle
int16 endAngle
uint8[] roadKindTypes
geometry_msgs/Point[] geometry
LinkCurvature[] linkCurvatures
LaneInfoMeta[] guidanceInfos
LinkIDType[] nextLinkIDs
LinkIDType[] previousLinkIDs
int8 roadClassType
uint8 constructionType
float32 linkLength
PointSpeedInfo[] pointSpeedLimit
uint8 mainActionAmap
uint8 assistantActionAmap
#
# Cap'n Proto struct definition:
# struct Link {
#     linkID @0 :LinkIDType;
#     laneNumSum @1 :UInt8;
#     laneNumS2E @2 :UInt8;
#     laneNumE2S @3 :UInt8;
#     linkDirection @4 :UInt8;
#     speedLimitS2E @5 :UInt8;
#     speedLimitE2S @6 :UInt8;
#     speedClassType @7 :UInt8;
#     startAngle @8 :Int16;
#     endAngle @9 :Int16;
#     roadKindTypes @10 :List(UInt8);
#     geometry @11 :List(Geo.Point);
#     linkCurvatures @12 :List(LinkCurvature);
#     guidanceInfos @13 :List(LaneInfoMeta);
#     nextLinkIDs @14 :List(LinkIDType);
#     previousLinkIDs @15 :List(LinkIDType);
#     roadClassType @16 :Int8;
#     constructionType @17 :UInt8;
#     linkLength @18 :Float32;
#     pointSpeedLimit @19 :List(PointSpeedInfo);
#     mainActionAmap @20 :UInt8;
#     assistantActionAmap @21 :UInt8;
# }
