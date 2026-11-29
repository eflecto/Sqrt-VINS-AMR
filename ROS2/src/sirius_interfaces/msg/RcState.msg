# stamp is the receipt time of the latest good channels frame (zero before first frame).
std_msgs/Header header
uint16[16] channels
bool channels_fresh
# -1 when link statistics are missing or stale. Otherwise 0..100 percent.
int16 uplink_quality
# True only with fresh channels and fresh nonzero link quality.
bool valid
