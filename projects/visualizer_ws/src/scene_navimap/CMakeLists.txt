cmake_minimum_required(VERSION 3.5)
project(scene_navimap)

set(CMAKE_INSTALL_PREFIX /usr/local)  

find_package(catkin REQUIRED COMPONENTS
        roscpp
        std_msgs
        geometry_msgs
        nav_msgs
        sensor_msgs
        message_generation
        )

file(GLOB MSG_FILES RELATIVE 
        ${PROJECT_SOURCE_DIR}/msg 
        "msg/*.msg"
)

message("----------------------------------------")
message(${MSG_FILES})
message("----------------------------------------")

add_message_files(
        FILES
        ${MSG_FILES}
)

generate_messages(
        DEPENDENCIES
        std_msgs
        geometry_msgs
        nav_msgs
        sensor_msgs
)

catkin_package(
        CATKIN_DEPENDS 
        message_runtime  
)

include_directories(
        ${catkin_INCLUDE_DIRS}
)