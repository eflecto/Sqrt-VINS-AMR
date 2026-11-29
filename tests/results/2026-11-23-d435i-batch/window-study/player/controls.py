#!/usr/bin/env python3
"""Local playback controls for the first-walk ROS 2 visualization."""
import json
import math
import os
import sys
import time

os.environ["ROS_DOMAIN_ID"] = "88"

import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from std_msgs.msg import String


def clock(seconds):
    tenths = max(0, int(seconds * 10))
    minutes, rest = divmod(tenths, 600)
    return f"{minutes}:{rest // 10:02d}.{rest % 10}"


class Controls(Gtk.Window):
    def __init__(self, node):
        super().__init__(title="Сириус · Проигрыватель RViz")
        self.node = node
        self.commands = node.create_publisher(String, "/first_walk/player/command", 10)
        self.status = node.create_subscription(
            String, "/first_walk/player/status", self.receive,
            QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT))
        self.duration = 0.0
        self.playing = self.dragging = self.updating = False
        self.requested_time = None
        self.seek_time = 0.0
        self.set_default_size(560, 130)
        self.set_border_width(12)
        self.set_keep_above(True)
        monitor = Gdk.Display.get_default().get_primary_monitor()
        if monitor is not None:
            work = monitor.get_workarea()
            self.move(work.x + 12, work.y + max(0, work.height - 196))
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.add(content)
        self.label = Gtk.Label(label="Ожидание времени записи…", xalign=0)
        content.pack_start(self.label, False, False, 0)
        self.slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, .1)
        self.slider.set_draw_value(False)
        self.slider.set_hexpand(True)
        self.slider.connect("button-press-event", self.begin_drag)
        self.slider.connect("button-release-event", self.end_drag)
        self.slider.connect("value-changed", self.slider_changed)
        content.pack_start(self.slider, False, False, 0)
        self.row = Gtk.Box(spacing=6)
        content.pack_start(self.row, False, False, 0)
        self.play = self.button("Пуск", self.toggle)
        self.button("В начало", lambda: self.send("restart"))
        self.button("−5 с", lambda: self.seek(self.slider.get_value() - 5))
        self.button("+5 с", lambda: self.seek(self.slider.get_value() + 5))
        self.rate = Gtk.ComboBoxText()
        for rate in (.25, .5, 1, 2, 4):
            self.rate.append(str(rate), f"{rate:g}×")
        self.rate.set_active_id("1")
        self.rate.connect("changed", self.rate_changed)
        self.row.pack_end(self.rate, False, False, 0)
        self.row.pack_end(Gtk.Label(label="Скорость"), False, False, 0)
        self.row.set_sensitive(False)
        self.slider.set_sensitive(False)
        self.connect("key-press-event", self.key_pressed)
        self.connect("destroy", Gtk.main_quit)
        GLib.timeout_add(35, self.spin_ros)

    def button(self, label, callback):
        widget = Gtk.Button(label=label)
        widget.connect("clicked", lambda _button: callback())
        self.row.pack_start(widget, False, False, 0)
        return widget

    def send(self, action, value=None):
        body = {"action": action}
        if value is not None:
            body["value"] = value
        self.commands.publish(String(data=json.dumps(body)))

    def toggle(self):
        self.send("pause" if self.playing else "play")

    def seek(self, value):
        self.requested_time = max(0.0, min(float(value), self.duration))
        self.seek_time = time.monotonic()
        self.send("seek", self.requested_time)

    def key_pressed(self, _window, event):
        if event.keyval == Gdk.KEY_space and self.row.get_sensitive():
            self.toggle()
            return True
        return False

    def rate_changed(self, widget):
        if not self.updating and widget.get_active_id():
            self.send("rate", float(widget.get_active_id()))

    def begin_drag(self, _widget, _event):
        self.dragging = True
        return False

    def end_drag(self, _widget, _event):
        GLib.idle_add(self.commit_drag)
        return False

    def commit_drag(self):
        self.dragging = False
        self.seek(self.slider.get_value())
        return False

    def slider_changed(self, widget):
        if self.updating:
            return
        value = widget.get_value()
        self.label.set_text(f"{clock(value)} / {clock(self.duration)}")
        if not self.dragging and self.slider.get_sensitive():
            self.seek(value)

    def receive(self, message):
        try:
            status = json.loads(message.data)
            now, duration, rate = (float(status[k]) for k in ("time_s", "duration_s", "rate"))
            playing = status["playing"]
            if not isinstance(playing, bool) or not all(map(math.isfinite, (now, duration, rate))) or duration <= 0:
                return
        except (KeyError, ValueError, TypeError):
            return
        self.updating = True
        try:
            if duration != self.duration:
                self.duration = duration
                self.slider.set_range(0, duration)
            self.playing = playing
            self.play.set_label("Пауза" if playing else "Пуск")
            self.rate.set_active_id(f"{rate:g}")
            if self.requested_time is not None and (
                    abs(now - self.requested_time) < .6 or time.monotonic() - self.seek_time > .8):
                self.requested_time = None
            if not self.dragging and self.requested_time is None:
                self.slider.set_value(now)
                self.label.set_text(f"{clock(now)} / {clock(duration)}")
            self.slider.set_sensitive(True)
            self.row.set_sensitive(True)
        finally:
            self.updating = False

    def spin_ros(self):
        if not rclpy.ok():
            Gtk.main_quit()
            return False
        rclpy.spin_once(self.node, timeout_sec=0)
        return True


if __name__ == "__main__":
    if "--check" in sys.argv:
        print(f"GTK {Gtk.MAJOR_VERSION}.{Gtk.MINOR_VERSION}, rclpy and std_msgs available")
        raise SystemExit(0)
    rclpy.init()
    node = Node("first_walk_player_controls")
    try:
        window = Controls(node)
        window.show_all()
        Gtk.main()
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
