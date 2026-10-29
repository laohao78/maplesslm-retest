# Auto-generated from L2_plus_local_msgs.capnp
uint64 id
uint64 leftLaneId
uint64 rightLaneId
LineSegment[] lineSegments
uint64 predecessorLanelineId
uint64 successorLanelineId
uint64[] curFatherLineId # add bining curbID 
#
# Cap'n Proto struct definition:
# struct LaneLine {
#     id @0 :UInt64;
#     leftLaneId @1 :UInt64;
#     rightLaneId @2 :UInt64;
#     lineSegments @3 :List(LineSegment);
#     predecessorLanelineId @4 :UInt64;
#     successorLanelineId @5 :UInt64;
#     curFatherLineId @6 :List(UInt64);  # add bining curbID
# }
