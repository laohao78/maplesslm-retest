# Auto-generated from scenenavimap.capnp
uint64 timestampNs
# vehicle pose
geometry_msgs/Point lla
float64 roll
float64 pitch
float64 yaw
# road info
uint64 linkId
float64 linkHeading
uint64 nextlinkId
float64 nextLinkHeading
# navigation info
KeyNode nextKeyNode
KeyNode nextNextKeyNode
uint8 navDirection
# lane info
uint8 refLaneId
uint8 laneNumber
uint64 curLaneId
#
# Cap'n Proto struct definition:
# struct VehicleState {
#     timestampNs @0 :UInt64;
#
# vehicle pose
#     lla @1 :Geo.Point;
#     roll @2 :Float64;
#     pitch @3 :Float64;
#     yaw @4 :Float64;
#
# road info
#     linkId @5 :UInt64;
#     linkHeading @6 :Float64;
#     nextlinkId @7 :UInt64;
#     nextLinkHeading @8 :Float64;
#
# navigation info
#     nextKeyNode @9 :KeyNode;
#     nextNextKeyNode @10 :KeyNode;
#     navDirection @11 :UInt8;
#
# lane info
#     refLaneId  @12 :UInt8;
#     laneNumber  @13 :UInt8;
#     curLaneId @14 :UInt64;
# }
