cmake_minimum_required(VERSION 3.0.2)
project(mapless_scene_visualizer)
find_package(catkin REQUIRED COMPONENTS roscpp rospy scene_navimap road_geometry geometry_msgs std_msgs visualization_msgs rviz pluginlib)
find_package(Qt5 REQUIRED COMPONENTS Widgets)
set(CMAKE_AUTOMOC ON)
catkin_package(LIBRARIES traffic_light_info_overlay)
include_directories(${catkin_INCLUDE_DIRS})
add_executable(traffic_light_visualizer_node src/traffic_light_visualizer.cpp)
target_compile_features(traffic_light_visualizer_node PRIVATE cxx_std_17)
add_dependencies(traffic_light_visualizer_node ${catkin_EXPORTED_TARGETS})
target_link_libraries(traffic_light_visualizer_node ${catkin_LIBRARIES})
add_library(traffic_light_info_overlay src/traffic_light_info_overlay.cpp)
target_compile_features(traffic_light_info_overlay PRIVATE cxx_std_17)
target_link_libraries(traffic_light_info_overlay ${catkin_LIBRARIES} Qt5::Widgets)
install(TARGETS traffic_light_visualizer_node
  RUNTIME DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION})
install(TARGETS traffic_light_info_overlay
  LIBRARY DESTINATION ${CATKIN_PACKAGE_LIB_DESTINATION})
install(FILES plugin_description.xml DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION})
catkin_install_python(PROGRAMS
  scripts/traffic_light_visualizer.py
  scripts/play_bag_from_config.py
  scripts/feature2_centerline_offsets.py
  scripts/prepare_viz_bag.py
  # 功能①的离线流程（报告）和功能②的离线量测，和可视化流程放在同一个包里
  scripts/binding_report.py
  scripts/binding_report_chart.py
  scripts/measure_centerline_offsets.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION})
# viz_common.py / centerline_geom.py 是被 import 的模块，不能放进 catkin_install_python：那个命令
# 在 devel 空间生成的是“转去执行源文件”的 wrapper，当模块 import 时里面没有任何定义（AttributeError）。
# devel 空间由脚本里的 sys.path 兜底，install 空间拷真实文件。
install(FILES scripts/viz_common.py scripts/centerline_geom.py
        DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION})
install(DIRECTORY launch rviz dae config DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION})
