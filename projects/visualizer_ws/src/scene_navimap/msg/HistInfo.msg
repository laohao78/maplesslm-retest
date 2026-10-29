# Auto-generated from header.capnp
# DO NOT EDIT directly, use the converter script

int16 sensorId
uint32 obstacleId
TimeStamp rawSensorCaptureTimestamp
TimeStamp sensorPerceptionCaptureTimestamp
TimeStamp sensorPerceptionOutputTimestamp
TimeStamp fusionCaptureTimestamp
TimeStamp fusionOutputTimestamp

# struct HistInfo {
#     sensorId @0 :Int16;
#     ## according to which type use histinfo
#     ## for object, => objectId
#     ## for road, => laneId
#     obstacleId @1 :UInt32;
#     rawSensorCaptureTimestamp @2 :TimeStamp;
#     sensorPerceptionCaptureTimestamp @3 :TimeStamp;
#     sensorPerceptionOutputTimestamp @4 :TimeStamp;
#     fusionCaptureTimestamp @5 :TimeStamp;
#     fusionOutputTimestamp @6 :TimeStamp;
# }