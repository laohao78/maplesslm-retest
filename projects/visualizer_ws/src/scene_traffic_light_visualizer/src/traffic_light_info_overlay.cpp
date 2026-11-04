#include <OGRE/Overlay/OgreOverlay.h>
#include <OGRE/Overlay/OgreOverlayContainer.h>
#include <OGRE/Overlay/OgreOverlayManager.h>
#include <OGRE/Overlay/OgreTextAreaOverlayElement.h>
#include <pluginlib/class_list_macros.h>
#include <rviz/display.h>
#include <rviz/properties/enum_property.h>
#include <rviz/properties/ros_topic_property.h>
#include <std_msgs/String.h>

#include <mutex>
#include <string>
#include <vector>

namespace scene_traffic_light_visualizer {
// RViz 原生 TEXT_VIEW_FACING 属于三维世界，会随相机移动。
// 该 Display 插件使用 Ogre Overlay，把关联信息固定在渲染窗口左上角。
class TrafficLightInfoOverlay : public rviz::Display {
  Q_OBJECT
 public:
  TrafficLightInfoOverlay() {
    topic_ = new rviz::RosTopicProperty(
        "Topic", "/traffic_light_visualizer/traffic_light_info",
        QString::fromStdString(ros::message_traits::datatype<std_msgs::String>()),
        "Traffic-light/lane association text", this, SLOT(updateTopic()));
    // 绑定结论单独一行、单独上色（红/绿/黄），所以用第二个 TextArea。
    // 留空则不订阅、不显示；默认给可视化节点发的那一路。
    binding_topic_ = new rviz::RosTopicProperty(
        "Binding Topic", "/traffic_light_visualizer/binding_status",
        QString::fromStdString(ros::message_traits::datatype<std_msgs::String>()),
        "One-line lane->light->stopline verdict (colored by signal)", this,
        SLOT(updateBindingTopic()));
    position_ = new rviz::EnumProperty("Position", "Top Left", "Overlay screen position", this,
                                       SLOT(updatePosition()));
    position_->addOption("Top Left", 0);
    position_->addOption("Bottom Right", 1);
    position_->addOption("Bottom Left", 2);
  }
  ~TrafficLightInfoOverlay() override {
    unsubscribe();
    destroyOverlay();
  }

 protected:
  void onInitialize() override {
    // 每个插件实例使用独立名称，避免用户添加多个 Display 时发生 Ogre 重名。
    const std::string suffix = std::to_string(reinterpret_cast<uintptr_t>(this));
    auto& manager = Ogre::OverlayManager::getSingleton();
    overlay_ = manager.create("TrafficLightInfoOverlay" + suffix);
    panel_ = static_cast<Ogre::OverlayContainer*>(
        manager.createOverlayElement("Panel", "TrafficLightInfoPanel" + suffix));
    panel_->setMetricsMode(Ogre::GMM_PIXELS);
    // 使用像素坐标并固定左上角，位置不会随三维相机缩放或旋转。
    // 面板要容纳“自车车道 + 停止线 + 红绿灯”三段文字，约 25 行。
    panel_->setDimensions(1000, 780);
    text_ = static_cast<Ogre::TextAreaOverlayElement*>(
        manager.createOverlayElement("TextArea", "TrafficLightInfoText" + suffix));
    text_->setMetricsMode(Ogre::GMM_PIXELS);
    text_->setPosition(0, 0);
    text_->setDimensions(980, 760);
    text_->setFontName("Liberation Sans");
    text_->setCharHeight(20);
    text_->setColour(Ogre::ColourValue(1, 1, 1, 1));
    // 初始不写字：没数据的时候屏幕上留一句 "Waiting..." 会挡住画面
    // （绑定结论那一行也是同理，失败时发空串直接清掉）。
    text_->setCaption("");
    panel_->addChild(text_);
    overlay_->add2D(panel_);
    overlay_->show();

    // 绑定结论：同一块屏幕左上角，压在信息面板上面一行。
    binding_overlay_ = manager.create("TrafficLightBindingOverlay" + suffix);
    binding_panel_ = static_cast<Ogre::OverlayContainer*>(
        manager.createOverlayElement("Panel", "TrafficLightBindingPanel" + suffix));
    binding_panel_->setMetricsMode(Ogre::GMM_PIXELS);
    binding_panel_->setDimensions(1000, 40);
    binding_panel_->setHorizontalAlignment(Ogre::GHA_LEFT);
    binding_panel_->setVerticalAlignment(Ogre::GVA_TOP);
    binding_panel_->setPosition(15, 15);
    binding_text_ = static_cast<Ogre::TextAreaOverlayElement*>(
        manager.createOverlayElement("TextArea", "TrafficLightBindingText" + suffix));
    binding_text_->setMetricsMode(Ogre::GMM_PIXELS);
    binding_text_->setPosition(0, 0);
    binding_text_->setDimensions(980, 30);
    binding_text_->setFontName("Liberation Sans");
    // 24 px 放不下"三个 id + nodeID"那一行（约 70 字符），压到 20 px 刚好占满宽度。
    binding_text_->setCharHeight(20);
    binding_text_->setColour(Ogre::ColourValue(.85f, .85f, .85f, 1));
    binding_text_->setCaption("");
    binding_panel_->addChild(binding_text_);
    binding_overlay_->add2D(binding_panel_);
    binding_overlay_->show();

    updatePosition();
    subscribe();
  }
  void onEnable() override {
    if (overlay_) overlay_->show();
    subscribe();
  }
  void onDisable() override {
    unsubscribe();
    if (overlay_) overlay_->hide();
  }
  void update(float, float) override {
    // ROS 回调只更新字符串；真正操作 Ogre 元素放在 RViz 渲染线程中完成。
    std::lock_guard<std::mutex> lock(mutex_);
    if (text_) text_->setCaption(caption_);
    if (binding_text_) {
      // 载荷格式 "code|勾叉句|明细|ASCII 行"：这里只显示 ASCII，颜色取 code 的
      // 最后一个字母（R/G/Y/W 是灯色，部分绑定时前面多一个 P）。
      // OGRE 字体没有中文字形，中文那两段是给 Qt 状态条用的。
      const std::string& p = binding_caption_;
      std::vector<std::string> parts;
      size_t start = 0;
      for (;;) {
        const size_t bar = p.find('|', start);
        if (bar == std::string::npos) {
          parts.push_back(p.substr(start));
          break;
        }
        parts.push_back(p.substr(start, bar - start));
        start = bar + 1;
      }
      if (parts.size() < 4) {
        binding_text_->setCaption("");
      } else {
        binding_text_->setCaption(parts[3]);
        // 部分绑定（code 以 P 开头）统一黄色，完整绑定按灯色。
        const bool partial = !parts[0].empty() && parts[0].front() == 'P';
        const char code = parts[0].empty() ? 'W' : parts[0].back();
        if (partial)
          binding_text_->setColour(Ogre::ColourValue(1.f, .85f, .1f, 1));
        else if (code == 'R')
          binding_text_->setColour(Ogre::ColourValue(1.f, .2f, .2f, 1));
        else if (code == 'G')
          binding_text_->setColour(Ogre::ColourValue(.2f, 1.f, .35f, 1));
        else if (code == 'Y')
          binding_text_->setColour(Ogre::ColourValue(1.f, .85f, .1f, 1));
        else
          binding_text_->setColour(Ogre::ColourValue(.85f, .85f, .85f, 1));
      }
    }
  }
 private Q_SLOTS:
  void updateTopic() {
    unsubscribe();
    subscribe();
  }
  void updateBindingTopic() {
    binding_sub_.shutdown();
    if (isEnabled() && binding_topic_ && !binding_topic_->getStdString().empty())
      binding_sub_ = update_nh_.subscribe(binding_topic_->getStdString(), 1,
                                          &TrafficLightInfoOverlay::bindingCallback, this);
  }
  void updatePosition() {
    if (!panel_) return;
    if (position_->getOptionInt() == 1) {
      panel_->setHorizontalAlignment(Ogre::GHA_RIGHT);
      panel_->setVerticalAlignment(Ogre::GVA_BOTTOM);
      panel_->setPosition(-665, -415);
    } else if (position_->getOptionInt() == 2) {
      panel_->setHorizontalAlignment(Ogre::GHA_LEFT);
      panel_->setVerticalAlignment(Ogre::GVA_BOTTOM);
      panel_->setPosition(15, -415);
    } else {
      panel_->setHorizontalAlignment(Ogre::GHA_LEFT);
      panel_->setVerticalAlignment(Ogre::GVA_TOP);
      // 上面留 40 px 给"绑定结论"那一行。
      panel_->setPosition(15, 55);
    }
  }

 private:
  void subscribe() {
    if (isEnabled())
      sub_ =
          update_nh_.subscribe(topic_->getStdString(), 1, &TrafficLightInfoOverlay::callback, this);
    updateBindingTopic();
  }
  void unsubscribe() {
    sub_.shutdown();
    binding_sub_.shutdown();
  }
  void bindingCallback(const std_msgs::String::ConstPtr& msg) {
    std::lock_guard<std::mutex> lock(mutex_);
    binding_caption_ = msg->data;
  }
  void callback(const std_msgs::String::ConstPtr& msg) {
    // 回调线程与 RViz 渲染线程之间通过 mutex 保护 caption_。
    std::lock_guard<std::mutex> lock(mutex_);
    caption_ = msg->data;
  }
  void destroyOverlay() {
    // Ogre 对象必须按“文字 -> 面板 -> Overlay”的顺序释放，避免 RViz 退出时报错。
    if (!overlay_) return;
    auto& m = Ogre::OverlayManager::getSingleton();
    overlay_->hide();
    overlay_->remove2D(panel_);
    m.destroyOverlayElement(text_);
    m.destroyOverlayElement(panel_);
    m.destroy(overlay_);
    overlay_ = nullptr;
    panel_ = nullptr;
    text_ = nullptr;
    if (!binding_overlay_) return;
    binding_overlay_->hide();
    binding_overlay_->remove2D(binding_panel_);
    m.destroyOverlayElement(binding_text_);
    m.destroyOverlayElement(binding_panel_);
    m.destroy(binding_overlay_);
    binding_overlay_ = nullptr;
    binding_panel_ = nullptr;
    binding_text_ = nullptr;
  }
  rviz::RosTopicProperty* topic_;
  rviz::RosTopicProperty* binding_topic_;
  rviz::EnumProperty* position_;
  ros::Subscriber sub_;
  ros::Subscriber binding_sub_;
  std::mutex mutex_;
  std::string caption_;
  std::string binding_caption_;
  Ogre::Overlay* overlay_ = nullptr;
  Ogre::OverlayContainer* panel_ = nullptr;
  Ogre::TextAreaOverlayElement* text_ = nullptr;
  Ogre::Overlay* binding_overlay_ = nullptr;
  Ogre::OverlayContainer* binding_panel_ = nullptr;
  Ogre::TextAreaOverlayElement* binding_text_ = nullptr;
};
}  // namespace scene_traffic_light_visualizer
PLUGINLIB_EXPORT_CLASS(scene_traffic_light_visualizer::TrafficLightInfoOverlay, rviz::Display)
#include "traffic_light_info_overlay.moc"
