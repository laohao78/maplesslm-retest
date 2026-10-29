# Auto-generated from L2_plus_local_msgs.capnp
MapHeader mapHeader
CurrentStatus curStatus
# semantic map data
LaneLine[] lines
StopLine[] stopLines
Area[] areas
TrafficLight[] trafficLights
TrafficSign[] trafficSigns
RoadMarker[] roadMarkers
Crosswalk[] crossWalks
Pole[] poles
#route map data
Lane[] lanes
LaneLink[] laneLinks
Section[] sections
SectionLink[] sectionLinks
SpeedBump[] speedBumps
Junction[] junctions
uint8 mapQuality


# using StdHeader = import "/ad_msg_idl/std_msgs/header.capnp";
# using Geo = import "/ad_msg_idl/std_msgs/geometry.capnp";
# using SDMap = import "/ad_msg_idl/l2plus_sdmap/sdmap_msgs.capnp";
# Cap'n Proto struct definition:
# struct RoadStruct {
#     mapHeader @0 :MapHeader;
#     curStatus @1 :CurrentStatus;
#
# semantic map data
#     lines @2 :List(LaneLine);
#     stopLines @3 :List(StopLine);
#     areas @4 :List(Area);
#     trafficLights @5 :List(TrafficLight);
#     trafficSigns @6 :List(TrafficSign);
#     roadMarkers @7 :List(RoadMarker);
#     crossWalks @8 :List(Crosswalk);
#     poles @9 :List(Pole);
#
#route map data
#     lanes @10 :List(Lane);
#     laneLinks @11 :List(LaneLink);
#     sections @12 :List(Section);
#     sectionLinks @13 :List(SectionLink);
#
#     speedBumps @14 :List(SpeedBump);
#     junctions @15 :List(Junction);
#
#     mapQuality @16 :UInt8;
# }
