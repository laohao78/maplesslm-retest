#include <road_geometry/RoadGeometryFrame.h>
#include <ros/ros.h>
#include <scene_navimap/SceneNaviMap.h>
#include <sensor_msgs/PointCloud2.h>
#include <std_msgs/String.h>
#include <visualization_msgs/MarkerArray.h>

#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <map>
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

// ---- 自车车道上下文用的枚举解码 ----
// 以下名字表与 mapless_lm/data_type/enum_type.hpp 一一对应，
// 变了枚举必须先改这里，否则 UI 会显示成 LaneType_数字。
std::string laneTypeName(uint8_t t) {
  static const char* names[] = {"Unknown",  "Normal",   "Express",  "Slow",
                                "Emergency", "EmgParking", "Climbing", "Escape",
                                "Entry",    "Exit",     "Accelerate", "Decelerate",
                                "Ramp"};
  return t < 13 ? names[t] : "LaneType_" + std::to_string(t);
}

std::string turnTypeName(uint32_t t) {
  // turnType 是位掩码：一个车道可以同时是"直行+左转"，不能当枚举查表。
  struct Entry {
    uint32_t bit;
    const char* name;
  };
  static const Entry kEntries[] = {
      {0x0001, "Left"},        {0x0002, "Right"},      {0x0004, "LeftU"},
      {0x0008, "RightU"},      {0x0010, "Straight"},   {0x0020, "LeftWait"},
      {0x0040, "NoLeft"},      {0x0080, "NoRight"},    {0x0100, "NoLeftU"},
      {0x0200, "NoRightU"},    {0x0400, "LeftMerge"},  {0x0800, "RightMerge"},
      {0x2000, "StraightWait"}};
  if (t == 0) return "Unknown";
  std::string out;
  for (const auto& e : kEntries) {
    if ((t & e.bit) == 0) continue;
    if (!out.empty()) out += "+";
    out += e.name;
  }
  return out.empty() ? "TurnType_" + std::to_string(t) : out;
}

std::string sectionTypeName(uint8_t t) {
  static const char* names[] = {"Unknown", "Main",   "Auxiliary", "EntryRamp",
                                "ExitRamp", "Ramp",  "JCT",       "Service",
                                "Intersection", "Roundabout", "Pedestrian", "Parallel",
                                "TollBooth", "Tunnel", "Bridge", "Viaduct",
                                "TollGate", "TollEntry", "TollExit", "Breakup"};
  return t < 20 ? names[t] : "SectionType_" + std::to_string(t);
}

// SDMap 节点号：tileID:nodeID。两者都为 0 表示这条要素没绑到导航图节点。
std::string nodeIdText(const scene_navimap::NodeIDType& n) {
  if (n.tileID == 0 && n.nodeID == 0) return "-";
  return std::to_string(n.tileID) + ":" + std::to_string(n.nodeID);
}

// ---- 中文名字：给"一句话结论"用 ----
// RViz 的 OGRE 字体（Liberation Sans）没有中文字形，中文只会画成方块；
// 所以中文句子只发给 Qt 状态条，RViz 面板里用下面 ASCII 版的那一行。
std::string turnTypeCn(uint32_t t) {
  // turnType 是位掩码，和 turnTypeName 用同一套位定义。
  struct Entry {
    uint32_t bit;
    const char* name;
  };
  static const Entry kEntries[] = {
      {0x0001, "左转"},      {0x0002, "右转"},      {0x0004, "掉头"},
      {0x0008, "右掉头"},    {0x0010, "直行"},      {0x0020, "左转等待"},
      {0x0040, "禁左"},      {0x0080, "禁右"},      {0x0100, "禁掉头"},
      {0x0200, "禁右掉头"},  {0x0400, "左并线"},    {0x0800, "右并线"},
      {0x2000, "直行等待"}};
  std::string out;
  for (const auto& e : kEntries) {
    if ((t & e.bit) == 0) continue;
    if (!out.empty()) out += "+";
    out += e.name;
  }
  return out;
}

// 灯色：文字用中文，颜色用 R/G/Y/W 一个字母表示（W = 无法判色）。
std::string statusCn(uint8_t s) {
  static const char* names[] = {"未知",     "无效",     "熄灭",   "绿灯", "黄灯",
                                "红灯",     "绿闪",     "黄闪",   "红闪", "全黑"};
  return s < 10 ? names[s] : "未知";
}

// 灯色对应的颜色字母，RViz/Qt 两边都按这个上色。
char statusColorCode(uint8_t s) {
  switch (s) {
    case 3:  // GREEN
    case 6:  // GREEN_FLASH
      return 'G';
    case 4:  // YELLOW
    case 7:  // YELLOW_FLASH
      return 'Y';
    case 5:  // RED
    case 8:  // RED_FLASH
      return 'R';
    default:
      return 'W';
  }
}

// 自车坐标系下的最近点距离；空点集返回 -1，表示无法计算。
double nearestDistance(const std::vector<geometry_msgs::Point>& pts) {
  double best = -1.0;
  for (const auto& p : pts) {
    const double d = std::sqrt(p.x * p.x + p.y * p.y);
    if (best < 0.0 || d < best) best = d;
  }
  return best;
}

std::string distanceText(double d) {
  if (d < 0) return "-";
  std::ostringstream out;
  out << std::fixed << std::setprecision(1) << d << "m";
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
    // 轻图（LDMap）中心线。roadstruct/RoadStruct 的消息包不在本工作区里，
    // 直接订阅设备侧已经拆好的中心线点云，字段与其它两路中心线一致。
    pnh_.param("ldmap_centerline_topic", ldmap_centerline_topic_,
               std::string("/ehr/ldmap/centerline"));
    // 中心线点云是打散的点，相邻点距离超过这个阈值就认为换了一条线，断开另起一段。
    pnh_.param("centerline_jump_threshold", centerline_jump_, 3.0);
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
    // 自车车道上下文 CSV。留空则不落盘；设了就每帧追加一行，供回归脚本读。
    pnh_.param("lane_context_csv", lane_context_csv_, std::string(""));
    if (!lane_context_csv_.empty()) {
      lane_csv_.open(lane_context_csv_, std::ios::out | std::ios::trunc);
      if (!lane_csv_) {
        ROS_WARN("Cannot open lane_context_csv: %s", lane_context_csv_.c_str());
      } else {
        lane_csv_ << "t_ns,rx,ry,cur_lane_id,section_id,section_type,section_class,seq,"
                     "lane_type,turn_type,length,max_speed,min_speed,left_line,right_line,"
                     "n_lights,light_ids,light_statuses,n_stoplines,stopline_ids,"
                     "nearest_light_id,nearest_light_dist,nearest_light_node,"
                     "nearest_stopline_id,nearest_stopline_dist,nearest_stopline_node\n";
      }
    }
    pub_ = pnh_.advertise<visualization_msgs::MarkerArray>("markers", 2);
    perception_pub_ = pnh_.advertise<visualization_msgs::MarkerArray>("perception_lane_markers", 2);
    // 大型 DAE 使用独立锁存话题，与地图 DELETEALL 和刷新逻辑隔离。
    ego_vehicle_pub_ =
        pnh_.advertise<visualization_msgs::MarkerArray>("ego_vehicle_marker", 1, true);
    info_pub_ = pnh_.advertise<std_msgs::String>("traffic_light_info", 2);
    binding_pub_ = pnh_.advertise<std_msgs::String>("binding_status", 2);
    sign_info_pub_ = pnh_.advertise<std_msgs::String>("traffic_sign_info", 2);
    // 三路中心线各发一个话题，RViz 里按来源分组，可以单独开关、单独比色。
    centerline_mapless_pub_ =
        pnh_.advertise<visualization_msgs::MarkerArray>("centerline_mapless_markers", 2);
    centerline_perception_pub_ =
        pnh_.advertise<visualization_msgs::MarkerArray>("centerline_perception_markers", 2);
    centerline_ldmap_pub_ =
        pnh_.advertise<visualization_msgs::MarkerArray>("centerline_ldmap_markers", 2);
    sub_ = nh_.subscribe(input_topic_, 1, &TrafficLightVisualizer::callback, this);
    perception_sub_ =
        nh_.subscribe(perception_topic_, 1, &TrafficLightVisualizer::perceptionCallback, this);
    ldmap_centerline_sub_ = nh_.subscribe(ldmap_centerline_topic_, 1,
                                          &TrafficLightVisualizer::ldmapCenterlineCallback, this);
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
    // 这个旋转配的是配置里实际用的 car1.dae（Y_UP）：绕 (0,1,1)/√2 转 180° 后，
    // 模型 +Y（车顶）→ base_link +Z，模型 -X（车头）→ +X。
    // 注意：如果换成 fallback 的 Audi_R8.dae（Z_UP、车头朝 -Y，而且带整套工作室布景），
    // 这个四元数就不对了，要改成绕 Z +90°：(0, 0, √.5, √.5)，否则车会横躺、车头朝下。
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
    // 中心线单独一个话题，和其余地图元素分开，便于三路对比。
    visualization_msgs::MarkerArray centerlines;
    auto clear_center = marker("", 0, 0, now);
    clear_center.action = visualization_msgs::Marker::DELETEALL;
    centerlines.markers.push_back(clear_center);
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
      centerlines.markers.push_back(centerline);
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

    // ---- 自车车道上下文：curLaneId → lane → section / 绑定的灯与停止线 ----
    // Lane 自己带 trafficLightIds / stopLineIds，所以不需要按距离去猜绑定；
    // 实测约一半的灯没有绑车道，这类灯只能靠下面的距离兜底，不是查错。
    const auto& rs = msg->roadStructure;
    std::map<uint64_t, const scene_navimap::TrafficLight*> light_by_id;
    for (const auto& light : rs.trafficLights) light_by_id[light.id] = &light;

    const uint64_t cur_lane_id = msg->vehicleState.curLaneId;
    const scene_navimap::Lane* ego_lane = nullptr;
    for (const auto& lane : rs.lanes) {
      if (lane.id == cur_lane_id) {
        ego_lane = &lane;
        break;
      }
    }

    // ---- 绑定结论：车道、灯、停止线三者互相绑定，且灯和停止线落在同一个 SDMap 节点 ----
    // "互相绑定"是双向的，两个方向都要成立：
    //   lane.trafficLightIds 含灯  AND  灯侧 laneId / laneIdVector 回指本车道
    //   lane.stopLineIds 含停止线  AND  停止线侧 laneIds 回指本车道
    // 只查一个方向会把"单向挂靠"也算成成功：00220 包 35.0 s 就是灯和停止线同为
    // node 4:9、灯也挂在自车车道上，但停止线只绑了 15713/15714/15715，自车车道
    // 201703427 不在里面 —— 单向判定会误报成功。
    std::string binding_code, binding_line1, binding_line2, binding_ascii;
    if (ego_lane != nullptr) {
      std::set<uint64_t> light_ids, stop_ids;
      for (const uint64_t id : ego_lane->trafficLightIds) {
        const auto it = light_by_id.find(id);
        if (it == light_by_id.end()) continue;
        const auto& light = *it->second;
        if (light.laneId == ego_lane->id ||
            std::find(light.laneIdVector.begin(), light.laneIdVector.end(), ego_lane->id) !=
                light.laneIdVector.end())
          light_ids.insert(id);
      }
      for (const uint64_t id : ego_lane->stopLineIds) {
        for (const auto& sl : rs.stopLines) {
          if (sl.id != id) continue;
          if (std::find(sl.laneIds.begin(), sl.laneIds.end(), ego_lane->id) != sl.laneIds.end())
            stop_ids.insert(id);
          break;
        }
      }

      // 只挑最近的灯；停止线分两种：任意已绑定的最近一条，以及"与灯同节点"的最近一条。
      const scene_navimap::TrafficLight* best_light = nullptr;
      double best_light_dist = 1e18;
      for (const uint64_t id : light_ids) {
        const auto it = light_by_id.find(id);
        if (it == light_by_id.end()) continue;
        const double d = std::hypot(it->second->centroid.x, it->second->centroid.y);
        if (d < best_light_dist) {
          best_light_dist = d;
          best_light = it->second;
        }
      }
      const scene_navimap::StopLine* any_stop = nullptr;   // 已绑定停止线里最近的
      double any_stop_dist = 1e18;
      for (const auto& sl : rs.stopLines) {
        if (stop_ids.count(sl.id) == 0) continue;
        const double d = nearestDistance(sl.points);
        if (d < 0) continue;
        if (d < any_stop_dist) {
          any_stop_dist = d;
          any_stop = &sl;
        }
      }
      const bool light_node_valid =
          best_light != nullptr &&
          !(best_light->nodeID.tileID == 0 && best_light->nodeID.nodeID == 0);
      const scene_navimap::StopLine* same_node_stop = nullptr;
      if (light_node_valid) {
        double best_stop_dist = 1e18;
        for (const auto& sl : rs.stopLines) {
          if (stop_ids.count(sl.id) == 0) continue;
          if (sl.nodeID.tileID != best_light->nodeID.tileID ||
              sl.nodeID.nodeID != best_light->nodeID.nodeID)
            continue;
          const double d = nearestDistance(sl.points);
          if (d < 0) continue;
          if (d < best_stop_dist) {
            best_stop_dist = d;
            same_node_stop = &sl;
          }
        }
      }

      // ---- 明细行要列出"车道 / 灯 / 停止线"三个 id 和 nodeID ----
      // 没绑只有两种：单向（谁未绑定谁）和互不绑定。要写清是哪种，就得把
      // "车道侧列了它"和"它指了这条车道"这两件事分开记。
      const scene_navimap::TrafficLight* cand_light = nullptr;
      bool cand_light_lane_lists = false, cand_light_back_refs = false;
      double cand_light_dist = 1e18;
      for (const auto& kv : light_by_id) {
        const auto& light = *kv.second;
        const bool lane_lists =
            std::find(ego_lane->trafficLightIds.begin(), ego_lane->trafficLightIds.end(),
                      light.id) != ego_lane->trafficLightIds.end();
        const bool back_refs =
            light.laneId == ego_lane->id ||
            std::find(light.laneIdVector.begin(), light.laneIdVector.end(), ego_lane->id) !=
                light.laneIdVector.end();
        if (!lane_lists && !back_refs) continue;   // 互不绑定，留到最后兜底
        const double d = std::hypot(light.centroid.x, light.centroid.y);
        if (d < cand_light_dist) {
          cand_light_dist = d;
          cand_light = &light;
          cand_light_lane_lists = lane_lists;
          cand_light_back_refs = back_refs;
        }
      }
      const scene_navimap::TrafficLight* loose_light = nullptr;
      if (cand_light == nullptr) {
        double d_best = 1e18;
        for (const auto& kv : light_by_id) {
          const double d = std::hypot(kv.second->centroid.x, kv.second->centroid.y);
          if (d < d_best) {
            d_best = d;
            loose_light = kv.second;
          }
        }
      }

      const scene_navimap::StopLine* cand_stop = nullptr;
      bool cand_stop_lane_lists = false, cand_stop_back_refs = false;
      double cand_stop_dist = 1e18;
      const scene_navimap::StopLine* loose_stop = nullptr;
      double loose_stop_dist = 1e18;
      for (const auto& sl : rs.stopLines) {
        const double d = nearestDistance(sl.points);
        if (d < 0) continue;
        if (d < loose_stop_dist) {
          loose_stop_dist = d;
          loose_stop = &sl;
        }
        const bool lane_lists =
            std::find(ego_lane->stopLineIds.begin(), ego_lane->stopLineIds.end(), sl.id) !=
            ego_lane->stopLineIds.end();
        const bool back_refs =
            std::find(sl.laneIds.begin(), sl.laneIds.end(), ego_lane->id) != sl.laneIds.end();
        if (!lane_lists && !back_refs) continue;
        if (d < cand_stop_dist) {
          cand_stop_dist = d;
          cand_stop = &sl;
          cand_stop_lane_lists = lane_lists;
          cand_stop_back_refs = back_refs;
        }
      }

      // 灯色跟着绑定成功的那盏灯走；灯没绑上就不报灯色（见下）。
      const scene_navimap::TrafficLight* shown_light = best_light;
      if (shown_light == nullptr) shown_light = cand_light ? cand_light : loose_light;
      const uint8_t light_status =
          (shown_light != nullptr && !shown_light->signals.empty())
              ? shown_light->signals.front().status
              : 0;
      const char light_color = statusColorCode(light_status);

      const bool light_ok = (best_light != nullptr);
      const bool stop_ok = (any_stop != nullptr);
      const bool node_ok = light_ok && stop_ok && (same_node_stop != nullptr);

      // 灯和停止线一个都没绑上就什么都不发：这种帧占 85%，输出只会变成噪声。
      if (light_ok || stop_ok) {
        const std::string turn_cn = turnTypeCn(ego_lane->turnType);
        // 第一行：中文写死"完整绑定/部分绑定"，再摆勾叉。
        // nodeID 这一项只在灯和停止线都绑上时才有意义，没绑齐就不列。
        binding_line1 = (node_ok ? std::string("完整绑定  ") : std::string("部分绑定  ")) +
                        "车道\xE2\x9C\x93  灯" + (light_ok ? "\xE2\x9C\x93" : "\xE2\x9C\x97") +
                        "  停止线" + (stop_ok ? "\xE2\x9C\x93" : "\xE2\x9C\x97");
        if (light_ok && stop_ok)
          binding_line1 +=
              std::string("  nodeID") + (node_ok ? "\xE2\x9C\x93" : "\xE2\x9C\x97");
        binding_line1 += " （" + (turn_cn.empty() ? std::string("转向未知") : turn_cn);
        // 没建立绑定关系就不替它报灯色。
        if (light_ok) binding_line1 += " · " + statusCn(light_status);
        binding_line1 += "）";

        // 第二行：三个 id + nodeID。没绑的一侧写清是单向还是互不绑定。
        std::string light_txt, stop_txt, node_txt;
        if (best_light != nullptr) {
          light_txt = "灯 #" + std::to_string(best_light->id);
        } else if (cand_light != nullptr) {
          const char* why = cand_light_lane_lists ? "灯未绑定车道" : "车道未绑定灯";
          light_txt = "灯 #" + std::to_string(cand_light->id) + "（" + why + "）";
        } else if (loose_light != nullptr) {
          light_txt = "灯 #" + std::to_string(loose_light->id) + "（互不绑定）";
        } else {
          light_txt = "灯 —";
        }

        if (any_stop != nullptr) {
          stop_txt = "停止线 #" + std::to_string(any_stop->id);
        } else if (cand_stop != nullptr) {
          const char* why = cand_stop_lane_lists ? "停止线未绑定车道" : "车道未绑定停止线";
          stop_txt = "停止线 #" + std::to_string(cand_stop->id) + "（" + why + "）";
        } else if (loose_stop != nullptr) {
          stop_txt = "停止线 #" + std::to_string(loose_stop->id) + "（互不绑定）";
        } else {
          stop_txt = "停止线 —";
        }

        if (node_ok) {
          node_txt = "nodeID " + nodeIdText(best_light->nodeID);
        } else if (light_ok && stop_ok) {
          node_txt = light_node_valid
                         ? "nodeID 灯 " + nodeIdText(best_light->nodeID) + " / 停止线 " +
                               nodeIdText(any_stop->nodeID)
                         : std::string("nodeID 0:0（灯未绑导航节点）");
        } else if (light_ok) {
          node_txt = light_node_valid
                         ? "nodeID " + nodeIdText(best_light->nodeID)
                         : std::string("nodeID 0:0（灯未绑导航节点）");
        } else if (stop_ok) {
          node_txt = (any_stop->nodeID.tileID == 0 && any_stop->nodeID.nodeID == 0)
                         ? std::string("nodeID 0:0（停止线未绑导航节点）")
                         : "nodeID " + nodeIdText(any_stop->nodeID);
        } else {
          node_txt = "nodeID —";
        }

        binding_line2 = "lane " + std::to_string(ego_lane->id) + " · " + light_txt + " · " +
                        stop_txt + " · " + node_txt;

        // RViz 只认得 ASCII（OGRE 字体没有中文字形），同一份信息压成一行。
        // 不加 [OK]/[PART] 前缀：完整还是部分，靠颜色区分。
        const scene_navimap::TrafficLight* ascii_light =
            best_light ? best_light : (cand_light ? cand_light : loose_light);
        const scene_navimap::StopLine* ascii_stop =
            any_stop ? any_stop : (cand_stop ? cand_stop : loose_stop);
        std::string node_ascii;
        if (node_ok)
          node_ascii = nodeIdText(best_light->nodeID);
        else if (light_ok && stop_ok && light_node_valid)
          node_ascii = nodeIdText(best_light->nodeID) + "/" + nodeIdText(any_stop->nodeID);
        else if (light_ok && light_node_valid)
          node_ascii = nodeIdText(best_light->nodeID);
        else if (stop_ok)
          node_ascii = nodeIdText(any_stop->nodeID);
        else
          node_ascii = "-";
        binding_ascii =
            "lane " + std::to_string(ego_lane->id) + "  light " +
            (ascii_light ? std::to_string(ascii_light->id) : std::string("-")) + "  stop " +
            (ascii_stop ? std::to_string(ascii_stop->id) : std::string("-")) + "  nodeID " +
            node_ascii + "  (" + turnTypeName(ego_lane->turnType);
        if (light_ok) binding_ascii += std::string(" ") + statusName(light_status);
        binding_ascii += ")";

        // 完整绑定按灯色，部分绑定统一黄色（哪一项断了看勾叉）。
        binding_code = node_ok ? std::string(1, light_color) : std::string("P") + light_color;
      }
    }

    // 明确数据归属：面板里每一行都出自 maplessLM 的 SceneNaviMap。
    // 用 ASCII 前缀是因为 OGRE 默认字体没有中文字形，中文会显示成方块。
    info += "[src] maplessLM: /maplesslm/scene_navi_map\n";
    info += "=== Ego ===\n";
    info += "curLaneId " + std::to_string(cur_lane_id);
    if (ego_lane == nullptr) {
      // 回放时定位未匹配到 LD 图就会出现这种情况，此时后面的"绑定"全是空。
      info += "  (not in lanes)\n";
    } else {
      const scene_navimap::Section* ego_section = nullptr;
      for (const auto& section : rs.sections) {
        if (section.id == ego_lane->sectionId) {
          ego_section = &section;
          break;
        }
      }
      info += "  section " + std::to_string(ego_lane->sectionId);
      if (ego_section != nullptr) info += " (" + sectionTypeName(ego_section->sectionType) + ")";
      info += "  seq " + std::to_string(ego_lane->sequenceId) + "\n";
      info += "laneType " + laneTypeName(ego_lane->laneType) + "  turn " +
              turnTypeName(ego_lane->turnType) + "  len " + distanceText(ego_lane->length) + "\n";
      info += "leftLine " + lastFiveDigits(ego_lane->leftLineId) + "  rightLine " +
              lastFiveDigits(ego_lane->rightLineId) + "\n";
      info += "bound lights:";
      if (ego_lane->trafficLightIds.empty()) info += " -";
      for (const uint64_t id : ego_lane->trafficLightIds) {
        info += " " + lastFiveDigits(id);
        const auto it = light_by_id.find(id);
        if (it != light_by_id.end() && !it->second->signals.empty())
          info += "(" + statusName(it->second->signals.front().status) + ")";
      }
      info += "\nbound stops:";
      if (ego_lane->stopLineIds.empty()) info += " -";
      for (const uint64_t id : ego_lane->stopLineIds) info += " " + lastFiveDigits(id);
      info += "\n";
    }

    // ---- 停止线：按到自车的距离排序，屏幕只显示最近 5 条 ----
    struct StopEntry {
      double dist;
      const scene_navimap::StopLine* sl;
    };
    std::vector<StopEntry> stop_entries;
    for (const auto& sl : rs.stopLines) stop_entries.push_back({nearestDistance(sl.points), &sl});
    std::sort(stop_entries.begin(), stop_entries.end(),
              [](const StopEntry& a, const StopEntry& b) {
                return (a.dist < 0 ? 1e9 : a.dist) < (b.dist < 0 ? 1e9 : b.dist);
              });
    info += "=== StopLines (" + std::to_string(stop_entries.size()) + ") ===\n";
    for (size_t i = 0; i < stop_entries.size() && i < 5; ++i) {
      info += "id " + lastFiveDigits(stop_entries[i].sl->id) + "  d " +
              distanceText(stop_entries[i].dist) + "  nodeID " +
              nodeIdText(stop_entries[i].sl->nodeID);
      if (!stop_entries[i].sl->laneIds.empty()) info += "  lanes";
      for (const uint64_t lane_id : stop_entries[i].sl->laneIds)
        info += " " + lastFiveDigits(lane_id);
      info += "\n";
    }
    info += "=== Lights ===\n";

    struct NearestLight {
      double dist = 1e9;
      const scene_navimap::TrafficLight* light = nullptr;
    } nearest_light;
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
      const double light_dist =
          std::sqrt(light.centroid.x * light.centroid.x + light.centroid.y * light.centroid.y);
      if (light_dist < nearest_light.dist) {
        nearest_light.dist = light_dist;
        nearest_light.light = &light;
      }
      info += "id " + lastFiveDigits(light.id) + "  d " + distanceText(light_dist) + "  ";
      for (const auto& signal : light.signals)
        info += std::string(statusName(signal.status)) + "/" + shapeName(signal.shape) + " ";
      info += " cd " + std::to_string(light.countdown) + "  nodeID " + nodeIdText(light.nodeID) +
              "  lanes ";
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
    sign_info += "[src] maplessLM: /maplesslm/scene_navi_map (trafficSigns)\n";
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
    centerline_mapless_pub_.publish(centerlines);

    // 绑定结论：勾叉句 + 明细 + 颜色。格式 "code|勾叉句|明细|ASCII 行"，
    // code 是灯色 R/G/Y/W，部分绑定时前缀 P（如 "PR"）。一个都没绑上发空串。
    // 中文给 Qt 状态条（回放器窗口），ASCII 给 RViz 的 OGRE 文字。
    {
      std_msgs::String binding_msg;
      if (!binding_line1.empty())
        binding_msg.data =
            binding_code + "|" + binding_line1 + "|" + binding_line2 + "|" + binding_ascii;
      binding_pub_.publish(binding_msg);
    }

    // ---- 逐帧写 CSV：与屏幕显示同一份数据，供回归脚本统计 ----
    if (lane_csv_.is_open()) {
      std::ostringstream row;
      row << msg->vehicleState.timestampNs << ','
          << msg->vehicleState.lla.x << ',' << msg->vehicleState.lla.y << ','
          << cur_lane_id << ',';
      if (ego_lane != nullptr) {
        const scene_navimap::Section* sec = nullptr;
        for (const auto& section : rs.sections)
          if (section.id == ego_lane->sectionId) { sec = &section; break; }
        row << ego_lane->sectionId << ','
            << (sec ? static_cast<int>(sec->sectionType) : -1) << ','
            << (sec ? static_cast<int>(sec->sectionClass) : -1) << ','
            << static_cast<int>(ego_lane->sequenceId) << ','
            << static_cast<int>(ego_lane->laneType) << ',' << ego_lane->turnType << ','
            << ego_lane->length << ',' << ego_lane->maxSpeed << ',' << ego_lane->minSpeed << ','
            << ego_lane->leftLineId << ',' << ego_lane->rightLineId << ',';

        // 绑定的灯：id 与颜色分开两列，便于统计"同色灯数"
        row << ego_lane->trafficLightIds.size() << ',';
        for (size_t i = 0; i < ego_lane->trafficLightIds.size(); ++i) {
          if (i) row << '|';
          row << ego_lane->trafficLightIds[i];
        }
        row << ',';
        for (size_t i = 0; i < ego_lane->trafficLightIds.size(); ++i) {
          if (i) row << '|';
          const auto it = light_by_id.find(ego_lane->trafficLightIds[i]);
          row << (it != light_by_id.end() && !it->second->signals.empty()
                      ? static_cast<int>(it->second->signals.front().status)
                      : -1);
        }
        row << ',';
        row << ego_lane->stopLineIds.size() << ',';
        for (size_t i = 0; i < ego_lane->stopLineIds.size(); ++i) {
          if (i) row << '|';
          row << ego_lane->stopLineIds[i];
        }
      } else {
        // 没有自车道时整段留空，连计数也不写 0 —— 0 会被下游当成真实值。
        // 每个逗号结束一个字段：11 个 → 列 5..15（车道信息），4 个 → 列 16..19，
        // 列 20 由下面的公共逗号收尾。
        row << ",,,,,,,,,,,";
        row << ",,,,";
      }
      row << ',';
      if (nearest_light.light != nullptr) {
        row << nearest_light.light->id << ',' << nearest_light.dist << ','
            << nodeIdText(nearest_light.light->nodeID);
      } else {
        row << ",,";
      }
      row << ',';
      if (!stop_entries.empty()) {
        row << stop_entries[0].sl->id << ',' << stop_entries[0].dist << ','
            << nodeIdText(stop_entries[0].sl->nodeID);
      } else {
        row << ",,";
      }
      row << '\n';
      lane_csv_ << row.str();
      lane_csv_.flush();
    }

    // 关联文字单独发布为 std_msgs/String，由 RViz Overlay 插件固定在左上角。
    std_msgs::String info_msg;
    info_msg.data = info.empty() ? "No traffic lights" : info;
    info_pub_.publish(info_msg);
    // 没有标志牌时也要保留第一行的来源，方便从面板直接看出数据归属。
    if (sign_index == 0) sign_info += "No traffic signs";
    std_msgs::String sign_info_msg;
    sign_info_msg.data = sign_info;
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

    // 感知中心线单独发一个话题，颜色用橙色，和 mapless（绿）、LDMap（青）区分开。
    // 略微抬高，避免三条线完全重合时互相闪烁。
    visualization_msgs::MarkerArray centerlines;
    auto clear_center = marker("", 0, visualization_msgs::Marker::DELETEALL, now);
    clear_center.action = visualization_msgs::Marker::DELETEALL;
    centerlines.markers.push_back(clear_center);
    int center_id = 0;
    for (const auto& center : msg->roadGeometry.centerlineResults) {
      std::vector<geometry_msgs::Point> points;
      points.reserve(center.pointsBv.size());
      for (const auto& p : center.pointsBv) points.push_back(point(p.x, p.y, 0.10));
      if (points.size() < 2) continue;
      auto center_marker =
          marker("perception_centerline", center_id++, visualization_msgs::Marker::LINE_LIST, now);
      center_marker.points = lineListPoints(points, true, centerline_dash_length_,
                                            centerline_dash_gap_);
      center_marker.scale.x = .14;
      center_marker.color.r = 1.;
      center_marker.color.g = .55;
      center_marker.color.b = .05;
      center_marker.color.a = 1.;
      centerlines.markers.push_back(center_marker);
    }
    perception_pub_.publish(output);
    centerline_perception_pub_.publish(centerlines);
  }

  // 轻图中心线点云 -> Marker。点云把各条中心线打散成一个点序列，
  // 相邻两点跳变超过阈值就断开，避免把两条不相干的车道连成一条线。
  void ldmapCenterlineCallback(const sensor_msgs::PointCloud2::ConstPtr& msg) {
    const ros::Time now = msg->header.stamp.isZero() ? ros::Time::now() : msg->header.stamp;
    visualization_msgs::MarkerArray out;
    auto clear = marker("", 0, 0, now);
    clear.action = visualization_msgs::Marker::DELETEALL;
    out.markers.push_back(clear);

    int ox = -1, oy = -1, oz = -1;
    for (const auto& f : msg->fields) {
      if (f.name == "x") ox = f.offset;
      else if (f.name == "y") oy = f.offset;
      else if (f.name == "z") oz = f.offset;
    }
    if (ox < 0 || oy < 0 || msg->point_step == 0 || msg->data.empty()) {
      ROS_WARN_THROTTLE(10, "LDMap centerline cloud has no x/y field, skipped");
      centerline_ldmap_pub_.publish(out);
      return;
    }

    const size_t count = static_cast<size_t>(msg->width) * msg->height;
    std::vector<geometry_msgs::Point> run;
    int marker_id = 0;
    auto flush = [&]() {
      if (run.size() < 2) {
        run.clear();
        return;
      }
      auto line =
          marker("ldmap_centerline", marker_id++, visualization_msgs::Marker::LINE_LIST, now);
      line.points = lineListPoints(run, true, centerline_dash_length_, centerline_dash_gap_);
      line.scale.x = .16;
      line.color.r = .10;
      line.color.g = .85;
      line.color.b = 1.0;
      line.color.a = .95;
      out.markers.push_back(line);
      run.clear();
    };
    for (size_t i = 0; i < count; ++i) {
      const uint8_t* base = msg->data.data() + i * msg->point_step;
      float x = 0.f, y = 0.f, z = 0.f;
      std::memcpy(&x, base + ox, sizeof(float));
      std::memcpy(&y, base + oy, sizeof(float));
      if (oz >= 0) std::memcpy(&z, base + oz, sizeof(float));
      const auto p = point(x, y, z);
      if (!run.empty()) {
        const auto& q = run.back();
        const double dx = p.x - q.x, dy = p.y - q.y;
        if (std::sqrt(dx * dx + dy * dy) > centerline_jump_) flush();
      }
      run.push_back(p);
    }
    flush();
    centerline_ldmap_pub_.publish(out);
  }

  ros::NodeHandle nh_, pnh_;
  ros::Subscriber sub_, perception_sub_, ldmap_centerline_sub_;
  ros::Publisher pub_, perception_pub_, ego_vehicle_pub_, info_pub_, sign_info_pub_,
      binding_pub_;
  ros::Publisher centerline_mapless_pub_, centerline_perception_pub_, centerline_ldmap_pub_;
  ros::Timer ego_vehicle_timer_;
  std::string frame_id_, input_topic_, perception_topic_, ldmap_centerline_topic_,
      ego_vehicle_mesh_;
  double centerline_jump_;
  std::string lane_context_csv_;
  std::ofstream lane_csv_;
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
