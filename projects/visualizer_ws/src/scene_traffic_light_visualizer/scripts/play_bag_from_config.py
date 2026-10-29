#!/usr/bin/env python3
"""从 ROS 参数服务器读取 bag 路径和播放倍率，再启动 rosbag play。

这个辅助节点的作用是让 bag 路径完全由 visualizer.yaml 管理。
"""

import os
import subprocess

import rospy


def main():
    rospy.init_node("bag_player")

    bag_path = os.path.expanduser(rospy.get_param("~bag_path", ""))
    playback_rate = float(rospy.get_param("~bag_playback_rate", 1.0))

    if not bag_path:
        rospy.logfatal("参数 ~bag_path 为空，请在 visualizer.yaml 中配置数据包路径。")
        return
    if not os.path.isfile(bag_path):
        rospy.logfatal("rosbag 文件不存在: %s", bag_path)
        return
    if playback_rate <= 0.0:
        rospy.logfatal("参数 ~bag_playback_rate 必须大于 0，当前值: %s", playback_rate)
        return

    command = ["rosbag", "play", "--clock", "-r", str(playback_rate), bag_path]
    rospy.loginfo("Playing rosbag: %s (rate: %.3f)", bag_path, playback_rate)
    process = subprocess.Popen(command)

    # roslaunch 关闭时，同步停止子进程，避免残留 rosbag play。
    def stop_bag():
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                process.kill()

    rospy.on_shutdown(stop_bag)

    rate = rospy.Rate(10)
    try:
        while not rospy.is_shutdown() and process.poll() is None:
            rate.sleep()
    except rospy.ROSInterruptException:
        # roslaunch 正常关闭时会中断 sleep，无需输出异常堆栈。
        pass

    if process.returncode not in (None, 0) and not rospy.is_shutdown():
        rospy.logerr("rosbag play 异常退出，返回码: %d", process.returncode)


if __name__ == "__main__":
    main()
