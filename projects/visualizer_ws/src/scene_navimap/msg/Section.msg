# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
uint8 sectionType
uint8 sectionClass
uint64 intersectionId
float32 length
# sorted from right to left
uint64[] laneIds
# road edge and laneline
# There may be multiple left and right borders. For example, it is composed of lane lines and curb edges
uint64[] leftBoundaryIds
uint64[] rightBoundaryIds
uint64[] successorLinkIds
uint64[] predecessorLinkIds
bool isRoutingSection
# check the quality of this section
uint8 quality
uint64[] junctionIds
#
# Cap'n Proto struct definition:
# struct Section {
#     id @0 :UInt64;
#     sectionType @1 :UInt8;
#     sectionClass @2 :UInt8;
#     intersectionId @3 :UInt64;
#     length @4 :Float32;
#
# sorted from right to left
#     laneIds @5 :List(UInt64);
#
# road edge and laneline
# There may be multiple left and right borders. For example, it is composed of lane lines and curb edges
#     leftBoundaryIds @6 :List(UInt64);
#     rightBoundaryIds @7 :List(UInt64);
#     successorLinkIds @8 :List(UInt64);
#     predecessorLinkIds @9  :List(UInt64);
#
#     isRoutingSection @10 :Bool;
#
# check the quality of this section
#     quality @11 :UInt8;
#      junctionIds @12 :List(UInt64);
# }
