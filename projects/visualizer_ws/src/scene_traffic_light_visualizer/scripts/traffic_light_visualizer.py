#!/usr/bin/env python3
"""Convert SceneNaviMap traffic lights to RViz MarkerArray without installed custom msgs."""

import math

import genpy.dynamic
import rospy
from geometry_msgs.msg import Point
from std_msgs.msg import ColorRGBA
from visualization_msgs.msg import Marker, MarkerArray


STATUS_NAMES = {
    0: "UNKNOWN", 1: "INVALID", 2: "OFF", 3: "GREEN", 4: "YELLOW",
    5: "RED", 6: "GREEN_FLASH", 7: "YELLOW_FLASH", 8: "RED_FLASH",
    9: "DARK",
}
SHAPE_NAMES = {
    0: "NONE", 1: "UNKNOWN", 2: "CIRCLE", 3: "PEDESTRIAN",
    4: "LEFT", 5: "STRAIGHT", 6: "RIGHT", 7: "U-TURN",
    8: "LEFT+STRAIGHT", 9: "LEFT+U-TURN", 10: "RIGHT+STRAIGHT",
    11: "BICYCLE", 12: "CLOSED", 13: "TIMER", 14: "ALLOW", 15: "OTHER",
}


class TrafficLightVisualizer:
    def __init__(self):
        self.frame_id = rospy.get_param("~frame_id", "base_link")
        self.map_field = rospy.get_param("~map_field", "roadStructure")
        self.show_text = rospy.get_param("~show_text", True)
        self.show_housing = rospy.get_param("~show_housing", True)
        self.show_base_link_axes = rospy.get_param("~show_base_link_axes", True)
        self.axes_length = float(rospy.get_param("~axes_length", 4.0))
        self.flash_hz = float(rospy.get_param("~flash_hz", 2.0))
        self.bright_alpha = float(rospy.get_param("~bright_alpha", 1.0))
        self.dark_alpha = float(rospy.get_param("~dark_alpha", 0.32))
        self.marker_pub = rospy.Publisher("~markers", MarkerArray, queue_size=2)
        self._message_classes = {}
        topic = rospy.get_param("~input_topic", "/maplesslm/scene_navi_map")
        self.sub = rospy.Subscriber(topic, rospy.AnyMsg, self.callback, queue_size=1)
        rospy.loginfo("Traffic-light visualizer: %s -> %s (frame=%s, field=%s)",
                      topic, self.marker_pub.resolved_name, self.frame_id, self.map_field)

    def deserialize(self, raw):
        header = raw._connection_header
        datatype = header["type"]
        key = header.get("md5sum", datatype)
        cls = self._message_classes.get(key)
        if cls is None:
            definition = header.get("message_definition", "")
            cls = genpy.dynamic.generate_dynamic(datatype, definition)[datatype]
            self._message_classes[key] = cls
            rospy.loginfo("Dynamically loaded %s (%s)", datatype, key)
        msg = cls()
        msg.deserialize(raw._buff)
        return msg

    @staticmethod
    def color(status, lit):
        # SceneNaviMap protocol: 3/4/5 are steady green/yellow/red; 6/7/8 flash.
        base_status = {6: 3, 7: 4, 8: 5}.get(status, status)
        rgb = {3: (0.05, 1.0, 0.10), 4: (1.0, 0.78, 0.02),
               5: (1.0, 0.04, 0.02)}.get(base_status, (0.22, 0.22, 0.22))
        if not lit or status in (0, 1, 2, 9):
            rgb = tuple(v * 0.16 for v in rgb)
        return ColorRGBA(rgb[0], rgb[1], rgb[2], 1.0 if lit else 0.32)

    def marker(self, ns, marker_id, marker_type, stamp):
        m = Marker()
        m.header.frame_id = self.frame_id
        m.header.stamp = stamp
        m.ns = ns
        m.id = marker_id
        m.type = marker_type
        m.action = Marker.ADD
        m.pose.orientation.w = 1.0
        m.lifetime = rospy.Duration(0.25)
        return m

    @staticmethod
    def arrow_segments(shape, radius):
        """Return LINE_LIST points in the light's local Y-Z face plane."""
        r = radius
        segments = []

        def line(y1, z1, y2, z2):
            segments.extend((Point(0.0, y1, z1), Point(0.0, y2, z2)))

        def left(z_offset=0.0):
            line(-r, z_offset, r, z_offset)
            line(r, z_offset, r * 0.35, z_offset + r * 0.55)
            line(r, z_offset, r * 0.35, z_offset - r * 0.55)

        def right(z_offset=0.0):
            line(r, z_offset, -r, z_offset)
            line(-r, z_offset, -r * 0.35, z_offset + r * 0.55)
            line(-r, z_offset, -r * 0.35, z_offset - r * 0.55)

        def straight(y_offset=0.0):
            line(y_offset, -r, y_offset, r)
            line(y_offset, r, y_offset + r * 0.55, r * 0.35)
            line(y_offset, r, y_offset - r * 0.55, r * 0.35)

        def uturn():
            # Piecewise semicircle plus downward return arrow.
            points = []
            for i in range(7):
                angle = math.pi * i / 6.0
                points.append((-r * math.cos(angle), r * 0.15 + r * math.sin(angle)))
            for a, b in zip(points, points[1:]):
                line(a[0], a[1], b[0], b[1])
            line(r, r * 0.15, r, -r)
            line(r, -r, r * 0.48, -r * 0.45)
            line(r, -r, r * 1.48, -r * 0.45)

        if shape == 4:
            left()
        elif shape == 5:
            straight()
        elif shape == 6:
            right()
        elif shape == 7:
            uturn()
        elif shape == 8:
            left(-r * 0.25)
            straight(-r * 0.25)
        elif shape == 9:
            left(-r * 0.35)
            uturn()
        elif shape == 10:
            right(-r * 0.25)
            straight(r * 0.25)
        return segments

    def callback(self, raw):
        try:
            msg = self.deserialize(raw)
            road = getattr(msg, self.map_field)
        except Exception as exc:
            rospy.logerr_throttle(2.0, "Cannot decode SceneNaviMap: %s", exc)
            return

        now = rospy.Time.now()
        flash_on = int(now.to_sec() * self.flash_hz * 2.0) % 2 == 0
        out = MarkerArray()
        delete = Marker(action=Marker.DELETEALL)
        out.markers.append(delete)

        if self.show_base_link_axes:
            axes = (("x", (self.axes_length, 0.0, 0.0), (1.0, 0.05, 0.05)),
                    ("y", (0.0, self.axes_length, 0.0), (0.05, 1.0, 0.05)),
                    ("z", (0.0, 0.0, self.axes_length), (0.10, 0.35, 1.0)))
            for axis_id, (name, endpoint, rgb) in enumerate(axes):
                axis = self.marker("base_link_axes", axis_id, Marker.ARROW, now)
                axis.points = [Point(0.0, 0.0, 0.0), Point(*endpoint)]
                axis.scale.x, axis.scale.y, axis.scale.z = 0.12, 0.25, 0.35
                axis.color = ColorRGBA(rgb[0], rgb[1], rgb[2], 1.0)
                out.markers.append(axis)
                axis_text = self.marker("base_link_axes_label", axis_id, Marker.TEXT_VIEW_FACING, now)
                axis_text.pose.position = Point(*endpoint)
                axis_text.text = "base_link %s" % name.upper()
                axis_text.scale.z = 0.45
                axis_text.color = ColorRGBA(rgb[0], rgb[1], rgb[2], 1.0)
                out.markers.append(axis_text)

        # Some SceneNaviMap frames contain the same physical light more than once.
        # Deduplicate by the protocol ID so RViz does not z-fight or over-brighten it.
        unique_lights = []
        seen_ids = set()
        for light in road.trafficLights:
            if light.id in seen_ids:
                continue
            seen_ids.add(light.id)
            unique_lights.append(light)

        for index, light in enumerate(unique_lights):
            base_id = index * 100
            q = light.quaternion
            valid_q = (q.x*q.x + q.y*q.y + q.z*q.z + q.w*q.w) > 1e-8
            quat = q if valid_q else None
            length = max(float(light.length), 0.20)
            width = max(float(light.width), 0.20)
            height = max(float(light.height), 0.20)

            if self.show_housing:
                housing = self.marker("traffic_light_housing", base_id, Marker.CUBE, now)
                housing.pose.position = light.centroid
                if quat is not None:
                    housing.pose.orientation = quat
                housing.scale.x, housing.scale.y, housing.scale.z = length, width, height
                housing.color = ColorRGBA(0.025, 0.025, 0.025, 0.82)
                out.markers.append(housing)

            signals = list(light.signals)
            for signal_index, signal in enumerate(signals):
                status = int(signal.status)
                flashing = status in (6, 7, 8)
                lit = flash_on if flashing else status in (3, 4, 5)
                shape_value = int(signal.shape)
                segments = self.arrow_segments(shape_value, 0.52)
                marker_type = Marker.LINE_LIST if segments else Marker.SPHERE
                lamp = self.marker("traffic_light_lamp", base_id + 10 + signal_index,
                                   marker_type, now)
                lamp.pose.position = light.centroid
                if quat is not None:
                    lamp.pose.orientation = quat
                # Keep the true center/orientation; enforce a readable RViz glyph size at long range.
                diameter = max(1.2, min(width, height) * 0.72)
                if segments:
                    lamp.points = segments
                    lamp.scale.x = 0.16  # LINE_LIST width
                else:
                    lamp.scale.x = lamp.scale.y = lamp.scale.z = diameter
                lamp.color = self.color(status, lit)
                lamp.color.a = self.bright_alpha if lit else self.dark_alpha
                out.markers.append(lamp)

                if self.show_text:
                    label = self.marker("traffic_light_label", base_id + 50 + signal_index,
                                        Marker.TEXT_VIEW_FACING, now)
                    label.pose.position.x = light.centroid.x
                    label.pose.position.y = light.centroid.y
                    label.pose.position.z = light.centroid.z + height * 0.75 + 0.35
                    shape = SHAPE_NAMES.get(int(signal.shape), "SHAPE_%d" % signal.shape)
                    state = STATUS_NAMES.get(status, "STATUS_%d" % status)
                    countdown = "  %ds" % light.countdown if light.countdown >= 0 else ""
                    label.text = "ID:%d  %s  %s%s" % (light.id, shape, state, countdown)
                    label.scale.z = 0.85
                    label.color = ColorRGBA(1.0, 1.0, 1.0, 0.95)
                    out.markers.append(label)

        self.marker_pub.publish(out)
        rospy.loginfo_throttle(5.0, "Published %d unique traffic lights (%d markers)",
                               len(unique_lights), len(out.markers) - 1)


if __name__ == "__main__":
    rospy.init_node("scene_traffic_light_visualizer")
    TrafficLightVisualizer()
    rospy.spin()
