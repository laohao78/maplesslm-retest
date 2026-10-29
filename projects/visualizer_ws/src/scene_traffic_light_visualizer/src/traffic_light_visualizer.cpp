#include <road_geometry/RoadGeometryFrame.h>
#include <ros/ros.h>
#include <scene_navimap/SceneNaviMap.h>
#include <std_msgs/String.h>
#include <visualization_msgs/MarkerArray.h>

#include <algorithm>
#include <cmath>
#include <iomanip>
#include <set>
#include <sstream>
#include <string>
#include <vector>

namespace {
// This file deliberately uses procedural RViz geometry instead of external
// image files. The result is deterministic, works offline, and provides a
// generic fallback for every TrafficSign.type value.
//
// 本文件使用程序化 Marker 绘制图形，而不是在运行时加载网络图片：
// 1. 可以完全离线运行；
// 2. 不会因为图片路径失效导致标志消失；
// 3. 对协议中 0～109 的交通标志类型始终保留通用兜底显示。
geometry_msgs::Point point(double x, double y, double z) {
  geometry_msgs::Point p;
  p.x = x;
  p.y = y;
  p.z = z;
  return p;
}

// 将折线转换为 LINE_LIST。虚线按指定的线段长度和间隔沿整条折线连续切分，
// 因而不会因为原始采样点疏密不同而变成忽长忽短的虚线。
std::vector<geometry_msgs::Point> lineListPoints(const std::vector<geometry_msgs::Point>& input,
                                                 bool dashed, double dash_length,
                                                 double gap_length) {
  std::vector<geometry_msgs::Point> output;
  if (input.size() < 2) return output;
  if (!dashed) {
    for (size_t i = 1; i < input.size(); ++i) {
      output.push_back(input[i - 1]);
      output.push_back(input[i]);
    }
    return output;
  }
  const double dash = std::max(0.05, dash_length);
  const double gap = std::max(0.05, gap_length);
  double pattern_position = 0.0;
  for (size_t i = 1; i < input.size(); ++i) {
    const auto& a = input[i - 1];
    const auto& b = input[i];
    const double dx = b.x - a.x, dy = b.y - a.y, dz = b.z - a.z;
    const double length = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (length < 1e-6) continue;
    double travelled = 0.0;
    while (travelled < length) {
      const bool visible = pattern_position < dash;
      const double remaining = (visible ? dash : dash + gap) - pattern_position;
      const double step = std::min(remaining, length - travelled);
      if (visible && step > 1e-6) {
        const auto interpolate = [&](double distance) {
          const double ratio = distance / length;
          return point(a.x + dx * ratio, a.y + dy * ratio, a.z + dz * ratio);
        };
        output.push_back(interpolate(travelled));
        output.push_back(interpolate(travelled + step));
      }
      travelled += step;
      pattern_position += step;
      if (pattern_position >= dash + gap - 1e-6) pattern_position = 0.0;
    }
  }
  return output;
}

// 地图和感知使用了不同的线型编号，不能共用同一张枚举表。
// SceneNaviMap：style=1 为实线，style=2 为虚线；当前 bag 的 5 为复合实线。
bool isMapDashedLine(uint8_t style) { return style == 2; }

// RoadGeometry：1/3/4/6/8/12 均包含虚线成分，定义来自感知消息协议。
bool isPerceptionDashedLine(uint8_t style) {
  return style == 1 || style == 3 || style == 4 || style == 6 || style == 8 || style == 12;
}

void setLaneLineColor(visualization_msgs::Marker& marker, bool yellow, bool boundary) {
  marker.color.a = 1.0;
  if (boundary) {
    marker.color.r = 1.0;
    marker.color.g = 0.08;
    marker.color.b = 0.05;
  } else if (yellow) {
    marker.color.r = 1.0;
    marker.color.g = 0.82;
    marker.color.b = 0.02;
  } else {
    marker.color.r = 0.95;
    marker.color.g = 0.95;
    marker.color.b = 0.95;
  }
}

void segment(std::vector<geometry_msgs::Point>& p, double y1, double z1, double y2, double z2) {
  // The lamp face is the local Y-Z plane; local X is its outward normal.
  // 红绿灯/标志牌的正面位于局部 Y-Z 平面，局部 X 轴是牌面的法向。
  // LINE_LIST 每两个点组成一条线段，所以这里一次压入两个点。
  p.push_back(point(0.0, y1, z1));
  p.push_back(point(0.0, y2, z2));
}

std::vector<geometry_msgs::Point> arrowPoints(uint8_t shape, double r) {
  // 根据 TrafficSignal.shape 生成方向箭头。返回值直接赋给 Marker.points。
  // 注意：结合当前数据的 quaternion 后，局部 -Y 在牌面上表现为“左”。
  std::vector<geometry_msgs::Point> p;
  // On the lamp face, local -Y appears as LEFT and local +Y as RIGHT.
  auto left = [&](double z = 0.) {
    segment(p, r, z, -r, z);
    segment(p, -r, z, -.35 * r, z + .55 * r);
    segment(p, -r, z, -.35 * r, z - .55 * r);
  };
  auto right = [&](double z = 0.) {
    segment(p, -r, z, r, z);
    segment(p, r, z, .35 * r, z + .55 * r);
    segment(p, r, z, .35 * r, z - .55 * r);
  };
  auto straight = [&](double y = 0.) {
    segment(p, y, -r, y, r);
    segment(p, y, r, y + .55 * r, .35 * r);
    segment(p, y, r, y - .55 * r, .35 * r);
  };
  auto uturn = [&]() {
    std::vector<std::pair<double, double>> curve;
    for (int i = 0; i < 7; ++i) {
      const double a = M_PI * i / 6.;
      curve.emplace_back(-r * std::cos(a), .15 * r + r * std::sin(a));
    }
    for (size_t i = 1; i < curve.size(); ++i)
      segment(p, curve[i - 1].first, curve[i - 1].second, curve[i].first, curve[i].second);
    segment(p, r, .15 * r, r, -r);
    segment(p, r, -r, .48 * r, -.45 * r);
    segment(p, r, -r, 1.48 * r, -.45 * r);
  };
  if (shape == 4)
    left();
  else if (shape == 5)
    straight();
  else if (shape == 6)
    right();
  else if (shape == 7)
    uturn();
  else if (shape == 8) {
    left(-.25 * r);
    straight(-.25 * r);
  } else if (shape == 9) {
    left(-.35 * r);
    uturn();
  } else if (shape == 10) {
    right(-.25 * r);
    straight(.25 * r);
  }
  return p;
}

std_msgs::ColorRGBA signalColor(uint8_t status, bool lit, double dark_alpha) {
  // status=3/4/5 分别为绿/黄/红常亮，6/7/8 分别为对应颜色闪烁。
  // status=0/1/2/9 以及闪烁的灭灯相位均使用低亮度颜色。
  const uint8_t base = status == 6 ? 3 : status == 7 ? 4 : status == 8 ? 5 : status;
  float r = .22f, g = .22f, b = .22f;
  if (base == 3) {
    r = .05f;
    g = 1.f;
    b = .10f;
  } else if (base == 4) {
    r = 1.f;
    g = .78f;
    b = .02f;
  } else if (base == 5) {
    r = 1.f;
    g = .04f;
    b = .02f;
  }
  if (!lit || status <= 2 || status == 9) {
    r *= .16f;
    g *= .16f;
    b *= .16f;
  }
  std_msgs::ColorRGBA c;
  c.r = r;
  c.g = g;
  c.b = b;
  c.a = lit ? 1.f : dark_alpha;
  return c;
}

geometry_msgs::Point moveAlongLocalX(const geometry_msgs::Point& center,
                                     const geometry_msgs::Quaternion& q, double distance) {
  // 将局部坐标中的 (distance, 0, 0) 用四元数旋转到 base_link，
  // 再叠加到中心点。用于把灯泡、箭头和标志图案移动到黑色底板前方。
  geometry_msgs::Point p = center;
  double norm = std::sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w);
  if (norm < 1e-8) {
    p.x += distance;
    return p;
  }
  const double x = q.x / norm, y = q.y / norm, z = q.z / norm, w = q.w / norm;
  p.x += distance * (1. - 2. * (y * y + z * z));
  p.y += distance * 2. * (x * y + w * z);
  p.z += distance * 2. * (x * z - w * y);
  return p;
}

std::string shapeName(uint8_t s) {
  static const char* names[] = {"NONE",          "UNKNOWN",     "CIRCLE",         "PEDESTRIAN",
                                "LEFT",          "STRAIGHT",    "RIGHT",          "U-TURN",
                                "LEFT+STRAIGHT", "LEFT+U-TURN", "RIGHT+STRAIGHT", "BICYCLE",
                                "CLOSED",        "TIMER",       "ALLOW",          "OTHER"};
  return s < 16 ? names[s] : "SHAPE_" + std::to_string(s);
}
std::string statusName(uint8_t s) {
  static const char* names[] = {"UNKNOWN", "INVALID",     "OFF",          "GREEN",     "YELLOW",
                                "RED",     "GREEN_FLASH", "YELLOW_FLASH", "RED_FLASH", "DARK"};
  return s < 10 ? names[s] : "STATUS_" + std::to_string(s);
}

std::string lastFiveDigits(uint64_t id) {
  // 地图 ID 很长，全部显示会严重遮挡画面。UI 中只显示十进制后 5 位，
  // 不足 5 位时在左侧补零；内部关联和去重仍然使用完整 uint64 ID。
  std::ostringstream out;
  out << std::setw(5) << std::setfill('0') << (id % 100000ULL);
  return out.str();
}

int speedLimitValue(uint32_t type) {
  // Values follow ad_planning/planning.capnp::TrafficSignType.
  // 这里把协议枚举转换为标志牌上需要绘制的实际限速数字。
  static const int values[] = {5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120};
  if (type >= 18 && type <= 30) return values[type - 18];
  if (type >= 53 && type <= 64) return (type - 52) * 10;
  if (type == 97) return 15;
  if (type == 98) return 35;
  return -1;
}

std::string trafficSignName(uint32_t type) {
  // Complete protocol table: indices 0..109 are the actual wire values.
  // 数组下标就是消息中的 TrafficSign.type，禁止调整数组元素顺序。
  // 即使当前 bag 未出现某一类型，也可以通过该表显示其协议名称。
  static const char* names[] = {"UNKNOWN",
                                "ROAD WORKS",
                                "STOP",
                                "NO OVERTAKING",
                                "END NO OVERTAKING",
                                "SCHOOL ZONE",
                                "MIN SPEED",
                                "MAX SPEED",
                                "END SPEED LIMIT",
                                "NO ENTRY",
                                "ALL LIMITS END",
                                "NO PARKING",
                                "HIGHWAY START",
                                "HIGHWAY END",
                                "LEFT CURVE",
                                "RIGHT CURVE",
                                "SERIES CURVES",
                                "OTHER",
                                "SPEED 5",
                                "SPEED 10",
                                "SPEED 20",
                                "SPEED 30",
                                "SPEED 40",
                                "SPEED 50",
                                "SPEED 60",
                                "SPEED 70",
                                "SPEED 80",
                                "SPEED 90",
                                "SPEED 100",
                                "SPEED 110",
                                "SPEED 120",
                                "END SPEED 5",
                                "END SPEED 10",
                                "END SPEED 20",
                                "END SPEED 30",
                                "END SPEED 40",
                                "END SPEED 50",
                                "END SPEED 60",
                                "END SPEED 70",
                                "END SPEED 80",
                                "END SPEED 90",
                                "END SPEED 100",
                                "END SPEED 110",
                                "END SPEED 120",
                                "MIN SPEED 50",
                                "MIN SPEED 60",
                                "MIN SPEED 70",
                                "MIN SPEED 80",
                                "MIN SPEED 90",
                                "MIN SPEED 100",
                                "MIN SPEED 110",
                                "OVERTAKE RESTRICTION",
                                "END OVERTAKE RESTRICTION",
                                "VARIABLE SPEED 10",
                                "VARIABLE SPEED 20",
                                "VARIABLE SPEED 30",
                                "VARIABLE SPEED 40",
                                "VARIABLE SPEED 50",
                                "VARIABLE SPEED 60",
                                "VARIABLE SPEED 70",
                                "VARIABLE SPEED 80",
                                "VARIABLE SPEED 90",
                                "VARIABLE SPEED 100",
                                "VARIABLE SPEED 110",
                                "VARIABLE SPEED 120",
                                "VARIABLE SIGN",
                                "MERGE LEFT",
                                "MERGE RIGHT",
                                "PEDESTRIANS",
                                "CHILDREN",
                                "STOP",
                                "GIVE WAY",
                                "NO LEFT TURN",
                                "NO RIGHT TURN",
                                "NO U-TURN",
                                "NO HORN",
                                "TURN LEFT",
                                "TURN RIGHT",
                                "PEDESTRIAN CROSSING",
                                "U-TURN LANE",
                                "LANES REDUCE",
                                "LANE REDUCING",
                                "WORK ZONE",
                                "LANE CHANGE",
                                "LEFT LANE",
                                "RIGHT LANE",
                                "TOLL GATE",
                                "LEFT+STRAIGHT LANE",
                                "RIGHT+STRAIGHT LANE",
                                "LEFT+U-TURN LANE",
                                "BUS LANE",
                                "TOLL AHEAD",
                                "SCHOOL SLOW",
                                "RAMP",
                                "MILITARY ZONE",
                                "RADIO ZONE",
                                "TRAFFIC SIGNAL",
                                "SPEED 15",
                                "SPEED 35",
                                "END SPEED 35",
                                "NO LEFT/RIGHT",
                                "NO PARKING",
                                "NO ENTRY",
                                "HEIGHT LIMIT",
                                "WEIGHT LIMIT",
                                "ENTRY LIMIT",
                                "STRAIGHT LIMIT",
                                "SKIP",
                                "WIDTH LIMIT",
                                "STRAIGHT LANE"};
  return type < 110 ? names[type] : "TYPE " + std::to_string(type);
}
}  // namespace

class TrafficLightVisualizer {
 public:
  TrafficLightVisualizer() : nh_(), pnh_("~") {
    // 所有参数均为私有参数，可使用 _参数名:=值 或 launch <param> 覆盖。
    pnh_.param("frame_id", frame_id_, std::string("base_link"));
    pnh_.param("input_topic", input_topic_, std::string("/maplesslm/scene_navi_map"));
    pnh_.param("perception_topic", perception_topic_,
               std::string("/perception/nv_cameras/road_geometry"));
    pnh_.param("flash_hz", flash_hz_, 2.0);
    pnh_.param("front_gap", front_gap_, 0.10);  // metres outside the housing face
    pnh_.param("face_offset_sign", face_sign_, 1.0);
    pnh_.param("dark_alpha", dark_alpha_, 0.32);
    pnh_.param("show_base_link_axes", show_axes_, true);
    pnh_.param("axes_length", axes_length_, 4.0);
    pnh_.param("show_ego_vehicle", show_ego_vehicle_, true);
    pnh_.param("ego_vehicle_mesh", ego_vehicle_mesh_,
               std::string("package://scene_traffic_light_visualizer/dae/models/Audi_R8.dae"));
    pnh_.param("ego_vehicle_mesh_scale", ego_vehicle_mesh_scale_, 1.0);
    pnh_.param("ego_vehicle_mesh_z", ego_vehicle_mesh_z_, 0.0);
    pnh_.param("ego_vehicle_publish_hz", ego_vehicle_publish_hz_, 10.0);
    pnh_.param("ego_vehicle_use_embedded_materials", ego_vehicle_use_embedded_materials_, false);
    pnh_.param("ego_vehicle_color_r", ego_vehicle_color_r_, 0.0);
    pnh_.param("ego_vehicle_color_g", ego_vehicle_color_g_, 0.47843);
    pnh_.param("ego_vehicle_color_b", ego_vehicle_color_b_, 0.87059);
    pnh_.param("ego_vehicle_color_a", ego_vehicle_color_a_, 1.0);
    // 标志牌图案相对外层底板的法向距离，需大于底板和内层牌面的半厚度之和。
    pnh_.param("traffic_sign_symbol_gap", traffic_sign_symbol_gap_, 0.24);
    // 普通车道虚线的间隔更小，中心线间隔更大，便于在 RViz 中区分。
    pnh_.param("lane_dash_length", lane_dash_length_, 2.0);
    pnh_.param("lane_dash_gap", lane_dash_gap_, 1.2);
    pnh_.param("centerline_dash_length", centerline_dash_length_, 2.0);
    pnh_.param("centerline_dash_gap", centerline_dash_gap_, 3.0);
    pub_ = pnh_.advertise<visualization_msgs::MarkerArray>("markers", 2);
    perception_pub_ = pnh_.advertise<visualization_msgs::MarkerArray>("perception_lane_markers", 2);
    // 大型 DAE 使用独立锁存话题，与地图 DELETEALL 和刷新逻辑隔离。
    ego_vehicle_pub_ =
        pnh_.advertise<visualization_msgs::MarkerArray>("ego_vehicle_marker", 1, true);
    info_pub_ = pnh_.advertise<std_msgs::String>("traffic_light_info", 2);
    sign_info_pub_ = pnh_.advertise<std_msgs::String>("traffic_sign_info", 2);
    sub_ = nh_.subscribe(input_topic_, 1, &TrafficLightVisualizer::callback, this);
    perception_sub_ =
        nh_.subscribe(perception_topic_, 1, &TrafficLightVisualizer::perceptionCallback, this);
    publishEgoVehicle();
    if (show_ego_vehicle_ && ego_vehicle_publish_hz_ > 0.0) {
      ego_vehicle_timer_ = nh_.createTimer(ros::Duration(1.0 / ego_vehicle_publish_hz_),
                                           &TrafficLightVisualizer::egoVehicleTimerCallback, this);
    }
    ROS_INFO("C++ traffic-light visualizer: %s -> %s", input_topic_.c_str(),
             pub_.getTopic().c_str());
  }

 private:
  visualization_msgs::Marker marker(const std::string& ns, int id, int type,
                                    const ros::Time& stamp) const {
    // 统一创建 Marker，避免每个绘制分支重复设置 frame、时间戳和生命周期。
    // namespace + id 共同决定 RViz 中 Marker 的唯一性。
    visualization_msgs::Marker m;
    m.header.frame_id = frame_id_;
    m.header.stamp = stamp;
    m.ns = ns;
    m.id = id;
    m.type = type;
    m.action = visualization_msgs::Marker::ADD;
    m.pose.orientation.w = 1.;
    m.lifetime = ros::Duration(.25);
    return m;
  }

  void publishEgoVehicle() {
    if (!show_ego_vehicle_) return;
    visualization_msgs::MarkerArray output;
    auto car =
        marker("ego_vehicle_mesh_", 0, visualization_msgs::Marker::MESH_RESOURCE, ros::Time(0));
    car.pose.position = point(0.0, 0.0, ego_vehicle_mesh_z_);
    car.type = visualization_msgs::Marker::MESH_RESOURCE;
    car.action = visualization_msgs::Marker::ADD;
    // 原始 Audi_R8.dae 使用 Z_UP，车头朝模型 -Y；绕 Z 轴 +90 度后对齐 base_link +X。
    car.pose.orientation.x = 0.0;
    car.pose.orientation.y = std::sqrt(0.5);
    car.pose.orientation.z = std::sqrt(0.5);
    car.pose.orientation.w = 0.0;
    car.scale.x = ego_vehicle_mesh_scale_;
    car.scale.y = ego_vehicle_mesh_scale_;
    car.scale.z = ego_vehicle_mesh_scale_;
    //car.mesh_resource = ;
    car.mesh_resource = ego_vehicle_mesh_;
    car.mesh_use_embedded_materials = ego_vehicle_use_embedded_materials_;
    car.color.r = ego_vehicle_color_r_;
    car.color.g = ego_vehicle_color_g_;
    car.color.b = ego_vehicle_color_b_;
    car.color.a = ego_vehicle_color_a_;
    // lifetime=0 表示永久保留；后续定时消息更新同一个 Marker，而不是创建新对象。
    car.lifetime = ros::Duration(0.0);
    output.markers.push_back(car);
    ego_vehicle_pub_.publish(output);
  }

  // 定时重复发布同一个 namespace + id。这里不发送 DELETEALL，因此 RViz 只更新已有车辆。
  void egoVehicleTimerCallback(const ros::TimerEvent&) { publishEgoVehicle(); }

  void callback(const scene_navimap::SceneNaviMap::ConstPtr& msg) {
    // SceneNaviMap 本身没有 std_msgs/Header，因此使用当前 ROS 时间作为 Marker 时间戳。
    const ros::Time now = ros::Time::now();
    const bool flash_on = static_cast<int>(now.toSec() * flash_hz_ * 2.) % 2 == 0;
    visualization_msgs::MarkerArray out;
    auto clear = marker("", 0, 0, now);
    clear.action = visualization_msgs::Marker::DELETEALL;
    out.markers.push_back(clear);
    // 1. 车辆参考系：绘制 base_link 三轴和简化本体车。
    // ROS 车辆坐标约定：X 向前、Y 向左、Z 向上。
    if (show_axes_) {
      const geometry_msgs::Point origin = point(0., 0., 0.);
      const geometry_msgs::Point ends[3] = {
          point(axes_length_, 0., 0.), point(0., axes_length_, 0.), point(0., 0., axes_length_)};
      const float colors[3][3] = {{1.f, .05f, .05f}, {.05f, 1.f, .05f}, {.10f, .35f, 1.f}};
      const char* names[3] = {"base_link X", "base_link Y", "base_link Z"};
      for (int axis_id = 0; axis_id < 3; ++axis_id) {
        auto axis = marker("base_link_axes", axis_id, visualization_msgs::Marker::ARROW, now);
        axis.points = {origin, ends[axis_id]};
        axis.scale.x = .12;
        axis.scale.y = .25;
        axis.scale.z = .35;
        axis.color.r = colors[axis_id][0];
        axis.color.g = colors[axis_id][1];
        axis.color.b = colors[axis_id][2];
        axis.color.a = 1.;
        out.markers.push_back(axis);
        auto label = marker("base_link_axes_label", axis_id,
                            visualization_msgs::Marker::TEXT_VIEW_FACING, now);
        label.pose.position = ends[axis_id];
        label.text = names[axis_id];
        label.scale.z = .45;
        label.color = axis.color;
        out.markers.push_back(label);
      }
    }
    // 2. 地图标注：绘制车道中心线、Lane ID 和边界车道线 Line ID。
    std::set<uint64_t> seen_lanes;
    int lane_index = 0;
    for (const auto& lane : msg->roadStructure.lanes) {
      if (!seen_lanes.insert(lane.id).second) continue;
      auto points = !lane.centerLocalPoints.empty() ? lane.centerLocalPoints : lane.centerPoints;
      if (points.size() < 2) continue;
      // The recorded map PointCloud2 topics flatten map geometry to Z=0.
      // Apply the same convention so centerlines lie exactly on that map plane.
      // bag 自带的地图点云已经把 Z 压到 0；这里必须使用相同规则，
      // 否则 SceneNaviMap 中保留高程的中心线会“漂浮”在地图平面之外。
      for (auto& p : points) p.z = 0.0;
      auto centerline =
          marker("lane_centerline", lane_index, visualization_msgs::Marker::LINE_LIST, now);
      // 中心线统一显示为绿色虚线，虚线长度不受原始点云采样间距影响。
      centerline.points = lineListPoints(points, true, centerline_dash_length_,
                                         centerline_dash_gap_);
      centerline.scale.x = .16;
      centerline.color.r = .05;
      centerline.color.g = 1.;
      centerline.color.b = .12;
      centerline.color.a = .95;
      out.markers.push_back(centerline);
      auto lane_text =
          marker("lane_id", lane_index, visualization_msgs::Marker::TEXT_VIEW_FACING, now);
      lane_text.pose.position = points[points.size() / 2];
      lane_text.pose.position.z += .35;
      lane_text.text = "Lane ID:" + lastFiveDigits(lane.id);
      lane_text.scale.z = .48;
      lane_text.color.r = 1.;
      lane_text.color.g = .65;
      lane_text.color.b = .08;
      lane_text.color.a = 1.;
      out.markers.push_back(lane_text);
      ++lane_index;
    }

    // 在每条边界车道线的第一个有效线段中点显示 Line ID。
    // 一条 LaneLine 可能包含多个 LineSegment，因此需要逐段寻找有效点集。
    std::set<uint64_t> seen_lines;
    int line_label_index = 0;
    for (const auto& line : msg->roadStructure.lines) {
      if (!seen_lines.insert(line.id).second) continue;
      geometry_msgs::Point midpoint;
      bool has_midpoint = false;
      for (const auto& segment : line.lineSegments) {
        auto points = !segment.localPoints.empty() ? segment.localPoints : segment.points;
        if (!points.empty()) {
          if (!has_midpoint) {
            midpoint = points[points.size() / 2];
            has_midpoint = true;
          }
          for (auto& p : points) p.z = 0.03;
          auto line_marker = marker("map_lane_line", static_cast<int>(segment.id & 0x7fffffff),
                                    visualization_msgs::Marker::LINE_LIST, now);
          // type=5 是当前地图中的道路边界；更大的类型也按墙、栏栅等边界处理。
          const bool boundary = segment.type >= 5;
          line_marker.points = lineListPoints(points, isMapDashedLine(segment.style),
                                              lane_dash_length_, lane_dash_gap_);
          line_marker.scale.x = std::max(0.10f, segment.width);
          // SceneNaviMap：color=1 白色，color=2 黄色。
          setLaneLineColor(line_marker, segment.color == 2, boundary);
          out.markers.push_back(line_marker);
        }
      }
      if (!has_midpoint) continue;
      auto line_text = marker("lane_line_id", line_label_index++,
                              visualization_msgs::Marker::TEXT_VIEW_FACING, now);
      line_text.pose.position = midpoint;
      line_text.pose.position.z = .58;
      line_text.text = "Line ID:" + lastFiveDigits(line.id);
      line_text.scale.z = .42;
      line_text.color.r = .25;
      line_text.color.g = .75;
      line_text.color.b = 1.;
      line_text.color.a = 1.;
      out.markers.push_back(line_text);
    }

    // 3. 红绿灯以及固定在屏幕左上角的“红绿灯-车道”关联文字。
    std::set<uint64_t> seen;
    int index = 0;
    std::string info;
    for (const auto& light : msg->roadStructure.trafficLights) {
      if (!seen.insert(light.id).second) continue;
      const int base = index++ * 100;
      const double length = std::max(.20f, light.length), width = std::max(.20f, light.width),
                   height = std::max(.20f, light.height);
      auto housing = marker("traffic_light_housing", base, visualization_msgs::Marker::CUBE, now);
      housing.pose.position = light.centroid;
      housing.pose.orientation = light.quaternion;
      housing.scale.x = length;
      housing.scale.y = width;
      housing.scale.z = height;
      housing.color.r = .025;
      housing.color.g = .025;
      housing.color.b = .025;
      housing.color.a = 1.;
      out.markers.push_back(housing);

      // Critical fix: put the glyph beyond the front face, not at the cube center.
      // 不能把灯泡/箭头放在黑色壳体中心，否则会被不透明 CUBE 遮住。
      // 前移距离 = 壳体厚度一半 + front_gap。
      const double face_distance = face_sign_ * (length * .5 + front_gap_);
      const auto face_center = moveAlongLocalX(light.centroid, light.quaternion, face_distance);
      for (size_t i = 0; i < light.signals.size(); ++i) {
        const auto& signal = light.signals[i];
        const bool flashing = signal.status >= 6 && signal.status <= 8;
        const bool lit = flashing ? flash_on : (signal.status >= 3 && signal.status <= 5);
        auto lines = arrowPoints(signal.shape, .52);
        auto lamp = marker("traffic_light_lamp", base + 10 + i,
                           lines.empty() ? visualization_msgs::Marker::SPHERE
                                         : visualization_msgs::Marker::LINE_LIST,
                           now);
        lamp.pose.position = face_center;
        lamp.pose.orientation = light.quaternion;
        lamp.color = signalColor(signal.status, lit, dark_alpha_);
        if (lines.empty())
          lamp.scale.x = lamp.scale.y = lamp.scale.z = 1.2;
        else {
          lamp.points = lines;
          lamp.scale.x = .16;
        }
        out.markers.push_back(lamp);
        auto text = marker("traffic_light_label", base + 50 + i,
                           visualization_msgs::Marker::TEXT_VIEW_FACING, now);
        text.pose.position = face_center;
        text.pose.position.z += height * .75 + .35;
        text.text = "ID:" + std::to_string(light.id);
        text.scale.z = .85;
        text.color.r = text.color.g = text.color.b = 1.;
        text.color.a = .95;
        out.markers.push_back(text);
      }
      std::vector<uint64_t> lane_ids = light.laneIdVector;

      if (lane_ids.empty() && light.laneId != 0) lane_ids.push_back(light.laneId);
      info += "Traffic Light ID: " + std::to_string(light.id) + "    Lane ID: ";
      if (lane_ids.empty())
        info += "-";
      else
        for (size_t i = 0; i < lane_ids.size(); ++i) {
          if (i) info += "/";
          info += lastFiveDigits(lane_ids[i]);
        }
      info += "\n";
    }

    // 4. 交通标志。底板使用消息中的 centroid/quaternion/尺寸，图案沿局部 X
    // 法向移动到牌面外侧，坐标约定与红绿灯保持一致。
    std::set<uint64_t> seen_signs;
    int sign_index = 0;
    std::string sign_info;
    for (const auto& sign : msg->roadStructure.trafficSigns) {
      if (!seen_signs.insert(sign.id).second) continue;
      const int base = sign_index++ * 100;
      const double depth = std::max(.12f, sign.length),
                   diameter = std::max(.80, static_cast<double>(sign.width) * 1.45);
      const double face_distance = face_sign_ * (depth * .5 + front_gap_);
      const auto face = moveAlongLocalX(sign.centroid, sign.quaternion, face_distance);
      // Dedicated symbols are selected by the documented enum value. Types
      // without a dedicated symbol still receive a plate and protocol label.
      // 常用类型绘制专用图案；暂未实现专用图案的类型仍显示通用底板、ID 和
      // trafficSignName() 返回的协议名称，保证任何 type 都不会完全不可见。
      const int speed = speedLimitValue(sign.type);
      const bool direction = sign.type == 76 || sign.type == 77 || sign.type == 79 ||
                             sign.type == 84 || sign.type == 85 || sign.type == 87 ||
                             sign.type == 88 || sign.type == 89 || sign.type == 109;

      auto plate = marker("traffic_sign_plate", base, visualization_msgs::Marker::SPHERE, now);
      plate.pose.position = face;
      plate.pose.orientation = sign.quaternion;
      plate.scale.x = .14;
      plate.scale.y = diameter;
      plate.scale.z = diameter;
      if (direction) {
        plate.color.r = .04;
        plate.color.g = .28;
        plate.color.b = .92;
      } else if (sign.type == 66 || sign.type == 67 || sign.type == 68 || sign.type == 69 ||
                 sign.type == 80 || sign.type == 81 || sign.type == 82) {
        plate.color.r = 1.;
        plate.color.g = .72;
        plate.color.b = .05;
      } else {
        plate.color.r = 1.;
        plate.color.g = .08;
        plate.color.b = .05;
      }
      plate.color.a = .98;
      out.markers.push_back(plate);

      // 三层牌面必须沿法向留出明确间距，否则 RViz 深度测试会让后层被遮挡：
      // plate 位于 0；inner 位于 0.10 m；数字/箭头默认位于 0.24 m。
      auto inner = marker("traffic_sign_face", base, visualization_msgs::Marker::SPHERE, now);
      inner.pose.position = moveAlongLocalX(face, sign.quaternion, .10 * face_sign_);
      inner.pose.orientation = sign.quaternion;
      inner.scale.x = .15;
      inner.scale.y = diameter * .76;
      inner.scale.z = diameter * .76;
      inner.color.r = inner.color.g = inner.color.b = direction ? .10f : 1.f;
      inner.color.a = 1.;
      out.markers.push_back(inner);

      if (speed > 0 || sign.type == 103 || sign.type == 104 || sign.type == 108) {
        // 限速牌直接显示数字；限高、限重和限宽分别显示 H、W、WIDTH。
        auto value =
            marker("traffic_sign_symbol", base, visualization_msgs::Marker::TEXT_VIEW_FACING, now);
        value.pose.position =
            moveAlongLocalX(face, sign.quaternion, traffic_sign_symbol_gap_ * face_sign_);
        value.text = speed > 0 ? std::to_string(speed)
                               : (sign.type == 103   ? "H"
                                  : sign.type == 104 ? "W"
                                                     : "WIDTH");
        value.scale.z = diameter * .48;
        value.color.r = value.color.g = value.color.b = .03;
        value.color.a = 1.;
        out.markers.push_back(value);
      } else if (direction) {
        // 蓝底指示标志复用红绿灯箭头生成函数，确保左右方向定义一致。
        uint8_t arrow_shape = 5;
        if (sign.type == 76 || sign.type == 84)
          arrow_shape = 4;
        else if (sign.type == 77 || sign.type == 85)
          arrow_shape = 6;
        else if (sign.type == 79)
          arrow_shape = 7;
        else if (sign.type == 87)
          arrow_shape = 8;
        else if (sign.type == 88)
          arrow_shape = 10;
        else if (sign.type == 89)
          arrow_shape = 9;
        auto symbol =
            marker("traffic_sign_symbol", base, visualization_msgs::Marker::LINE_LIST, now);
        symbol.pose.position =
            moveAlongLocalX(face, sign.quaternion, traffic_sign_symbol_gap_ * face_sign_);
        symbol.pose.orientation = sign.quaternion;
        symbol.points = arrowPoints(arrow_shape, diameter * .31);
        symbol.scale.x = .11;
        symbol.color.r = symbol.color.g = symbol.color.b = 1.;
        symbol.color.a = 1.;
        out.markers.push_back(symbol);
      } else if (sign.type == 101) {
        // type=101：蓝底、红边、红色 X 的禁止停车标志。
        auto cross =
            marker("traffic_sign_symbol", base, visualization_msgs::Marker::LINE_LIST, now);
        cross.pose.position =
            moveAlongLocalX(face, sign.quaternion, traffic_sign_symbol_gap_ * face_sign_);
        cross.pose.orientation = sign.quaternion;
        const double r = diameter * .27;
        segment(cross.points, -r, -r, r, r);
        segment(cross.points, -r, r, r, -r);
        cross.scale.x = .12;
        cross.color.r = 1.;
        cross.color.g = .03;
        cross.color.b = .03;
        cross.color.a = 1.;
        out.markers.push_back(cross);
      }

      auto label =
          marker("traffic_sign_label", base, visualization_msgs::Marker::TEXT_VIEW_FACING, now);
      label.pose.position = face;
      label.pose.position.z += std::max(.5f, sign.height) * .65 + .35;
      label.text = "Sign ID:" + std::to_string(sign.id) + "  " + trafficSignName(sign.type);
      // 标志牌上方只作为近距离辅助标签，字号小于红绿灯 ID，减少遮挡。
      label.scale.z = .34;
      label.color.r = 1.;
      label.color.g = .95;
      label.color.b = .35;
      label.color.a = 1.;
      out.markers.push_back(label);

      // 生成右下角 Overlay 使用的“交通标志-车道”关联信息。
      std::vector<uint64_t> sign_lane_ids = sign.laneIdVector;
      if (sign_lane_ids.empty() && sign.laneId != 0) sign_lane_ids.push_back(sign.laneId);
      sign_info += "Traffic Sign ID: " + std::to_string(sign.id) + "    Lane ID: ";
      if (sign_lane_ids.empty()) {
        sign_info += "-";
      } else {
        for (size_t i = 0; i < sign_lane_ids.size(); ++i) {
          if (i != 0) sign_info += "/";
          sign_info += lastFiveDigits(sign_lane_ids[i]);
        }
      }
      sign_info += "\n";
    }
    pub_.publish(out);
    // 关联文字单独发布为 std_msgs/String，由 RViz Overlay 插件固定在左上角。
    std_msgs::String info_msg;
    info_msg.data = info.empty() ? "No traffic lights" : info;
    info_pub_.publish(info_msg);
    std_msgs::String sign_info_msg;
    sign_info_msg.data = sign_info.empty() ? "No traffic signs" : sign_info;
    sign_info_pub_.publish(sign_info_msg);
    ROS_INFO_THROTTLE(5, "Published %d lights, %d signs and %d lane centerlines (C++)", index,
                      sign_index, lane_index);
  }

  void perceptionCallback(const road_geometry::RoadGeometryFrame::ConstPtr& msg) {
    const ros::Time now = msg->header.stamp.isZero() ? ros::Time::now() : msg->header.stamp;
    visualization_msgs::MarkerArray output;
    auto clear = marker("", 0, visualization_msgs::Marker::DELETEALL, now);
    clear.action = visualization_msgs::Marker::DELETEALL;
    output.markers.push_back(clear);

    int marker_id = 0;
    for (const auto& line : msg->roadGeometry.lanelineResults) {
      std::vector<geometry_msgs::Point> points;
      points.reserve(line.worldPointsReproj.size());
      for (const auto& p : line.worldPointsReproj) points.push_back(point(p.x, p.y, 0.08));
      if (points.size() < 2) continue;
      auto lane_marker =
          marker("perception_lane_line", marker_id++, visualization_msgs::Marker::LINE_LIST, now);
      const bool boundary =
          line.edgeTypeId >= 3 || line.lanelineTypeId == 10 || line.lanelineTypeId == 11;
      lane_marker.points = lineListPoints(points, isPerceptionDashedLine(line.lanelineTypeId),
                                          lane_dash_length_, lane_dash_gap_);
      lane_marker.scale.x = std::max(0.12f, line.lanelineWidth / 100.0f);
      // RoadGeometry：colorId=2 白色，colorId=3 黄色。
      setLaneLineColor(lane_marker, line.colorId == 3, boundary);
      output.markers.push_back(lane_marker);
    }

    // 感知中心线与地图中心线统一用绿色，但略抬高，避免完全重合时闪烁。
    for (const auto& center : msg->roadGeometry.centerlineResults) {
      std::vector<geometry_msgs::Point> points;
      points.reserve(center.pointsBv.size());
      for (const auto& p : center.pointsBv) points.push_back(point(p.x, p.y, 0.10));
      if (points.size() < 2) continue;
      auto center_marker =
          marker("perception_centerline", marker_id++, visualization_msgs::Marker::LINE_LIST, now);
      // 感知中心线与地图中心线使用相同的绿色虚线样式。
      center_marker.points = lineListPoints(points, true, centerline_dash_length_,
                                            centerline_dash_gap_);
      center_marker.scale.x = .14;
      center_marker.color.r = .05;
      center_marker.color.g = 1.;
      center_marker.color.b = .12;
      center_marker.color.a = 1.;
      output.markers.push_back(center_marker);
    }
    perception_pub_.publish(output);
  }

  ros::NodeHandle nh_, pnh_;
  ros::Subscriber sub_, perception_sub_;
  ros::Publisher pub_, perception_pub_, ego_vehicle_pub_, info_pub_, sign_info_pub_;
  ros::Timer ego_vehicle_timer_;
  std::string frame_id_, input_topic_, perception_topic_ ,ego_vehicle_mesh_;
  double flash_hz_, front_gap_, face_sign_, dark_alpha_, axes_length_;
  double traffic_sign_symbol_gap_;
  double lane_dash_length_, lane_dash_gap_;
  double centerline_dash_length_, centerline_dash_gap_;
  double ego_vehicle_mesh_scale_, ego_vehicle_mesh_z_, ego_vehicle_publish_hz_;
  double ego_vehicle_color_r_, ego_vehicle_color_g_, ego_vehicle_color_b_, ego_vehicle_color_a_;
  bool show_axes_, show_ego_vehicle_, ego_vehicle_use_embedded_materials_;
};

int main(int argc, char** argv) {
  ros::init(argc, argv, "traffic_light_visualizer");
  TrafficLightVisualizer visualizer;
  ros::spin();
  return 0;
}
