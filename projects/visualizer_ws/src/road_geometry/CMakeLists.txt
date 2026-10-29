cmake_minimum_required(VERSION 3.0.2)
project(road_geometry)
find_package(catkin REQUIRED COMPONENTS message_generation std_msgs)
add_message_files(FILES Point2f.msg LMLanePoint2f.msg TimeStamp.msg HistInfo.msg LaneLine.msg
  StopLine.msg Freespace.msg Vectorf.msg Polygon2D.msg Crosswalk.msg SpeedBump.msg HolisticPath.msg
  CenterLine.msg RoadMarker.msg RoadGeometry.msg RoadGeometryFrame.msg)
generate_messages(DEPENDENCIES std_msgs)
catkin_package(CATKIN_DEPENDS message_runtime std_msgs)
