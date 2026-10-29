# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
uint64 sectionId
uint8 sequenceId
uint64 intersectionId
uint8 laneType
uint32 turnType
uint8 transType

uint64 leftLineId
uint64 rightLineId
uint64 leftLaneId
uint64 rightLaneId
float32 length

geometry_msgs/Point[] centerPoints
float32[] laneWidths
float32[] longitudinalSlopes
float32[] curvatureRadius

float32 maxSpeed
float32 minSpeed

uint64[] successorLinkIds
uint64[] predecessorLinkIds

uint64[] stopLineIds
uint64[] areaIds
uint64[] trafficLightIds
uint64[] trafficSignIds
uint64[] roadMarkerIds
uint64[] crossWalkIds
uint64[] speedBumpIds
geometry_msgs/Point[] centerLocalPoints
float32[] laneWidthsLocal
float32[] longitudinalSlopesLocal
float32[] curvatureRadiusLocal

SpeedIntervalInfo[] speedLimitVector

float32[] lateralSlopes

float32[] headings
#
# Cap'n Proto struct definition:
# struct Lane {
#     id @0 :UInt64;
#     sectionId @1 :UInt64;
#     sequenceId @2 :UInt8;
#     intersectionId @3 :UInt64;
#     laneType @4 :UInt8;
#     turnType @5 :UInt32;
#     transType @6 :UInt8;
#
#     leftLineId @7 :UInt64;
#     rightLineId @8 :UInt64;
#     leftLaneId @9 :UInt64;
#     rightLaneId @10 :UInt64;
#     length @11 :Float32;
#
#     centerPoints @12 :List(Geo.Point);
#     laneWidths @13 :List(Float32);
#     longitudinalSlopes @14 :List(Float32);
#     curvatureRadius @15 :List(Float32);
#
#     maxSpeed @16 :Float32;
#     minSpeed @17 :Float32;
#
#     successorLinkIds @18 :List(UInt64);
#     predecessorLinkIds @19 :List(UInt64);
#
#     stopLineIds @20 :List(UInt64);
#     areaIds @21 :List(UInt64);
#     trafficLightIds @22 :List(UInt64);
#     trafficSignIds @23 :List(UInt64);
#     roadMarkerIds @24 :List(UInt64);
#     crossWalkIds @25 :List(UInt64);
#     speedBumpIds @26 :List(UInt64);
#     centerLocalPoints @27 :List(Geo.Point);
#     laneWidthsLocal @28 :List(Float32);
#     longitudinalSlopesLocal @29 :List(Float32);
#     curvatureRadiusLocal @30 :List(Float32);
#
#     speedLimitVector @31 :List(SpeedIntervalInfo);
#
#     lateralSlopes @32 :List(Float32);
#
#     headings @33 :List(Float32);
# }
