# Auto-generated from scenenavimap.capnp
RoadStruct roadStructure
VehicleState vehicleState
SDMap sdMap
VehicleState vehicleStateMnop
SDMap sdMapMnop
RoadStruct naviTopo

#
# Cap'n Proto struct definition:
# struct SceneNaviMap {
#     roadStructure @0 :LocalMap.RoadStruct;
#     vehicleState @1 :VehicleState;
#     sdMap @2 :SdMap.SDMap;
#     vehicleStateMnop @3 :VehicleState;
#     sdMapMnop @4 :SdMap.SDMap;
#
# 1.在长期方案中，以节省以太网带宽为目标
# 2.因此，长期方案中 ， 要删除 /maplesslm/scene_navi_map_online
# 3.同时将需要显示的车道线信息填充到  /maplesslm/scene_navi_map 的 naviTopo 字段中
#     naviTopo @5 :LocalMap.RoadStruct;
# }
