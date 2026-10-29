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
    panel_->setDimensions(650, 400);
    text_ = static_cast<Ogre::TextAreaOverlayElement*>(
        manager.createOverlayElement("TextArea", "TrafficLightInfoText" + suffix));
    text_->setMetricsMode(Ogre::GMM_PIXELS);
    text_->setPosition(0, 0);
    text_->setDimensions(500, 400);
    text_->setFontName("Liberation Sans");
    text_->setCharHeight(32);
    text_->setColour(Ogre::ColourValue(1, 1, 1, 1));
    text_->setCaption("Waiting for traffic lights...");
    panel_->addChild(text_);
    overlay_->add2D(panel_);
    overlay_->show();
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
  }
 private Q_SLOTS:
  void updateTopic() {
    unsubscribe();
    subscribe();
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
      panel_->setPosition(15, 15);
    }
  }

 private:
  void subscribe() {
    if (isEnabled())
      sub_ =
          update_nh_.subscribe(topic_->getStdString(), 1, &TrafficLightInfoOverlay::callback, this);
  }
  void unsubscribe() { sub_.shutdown(); }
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
  }
  rviz::RosTopicProperty* topic_;
  rviz::EnumProperty* position_;
  ros::Subscriber sub_;
  std::mutex mutex_;
  std::string caption_;
  Ogre::Overlay* overlay_ = nullptr;
  Ogre::OverlayContainer* panel_ = nullptr;
  Ogre::TextAreaOverlayElement* text_ = nullptr;
};
}  // namespace scene_traffic_light_visualizer
PLUGINLIB_EXPORT_CLASS(scene_traffic_light_visualizer::TrafficLightInfoOverlay, rviz::Display)
#include "traffic_light_info_overlay.moc"
