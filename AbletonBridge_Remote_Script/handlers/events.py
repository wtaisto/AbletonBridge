"""Event system: register LOM listeners and push debounced events over TCP.

Events are unsolicited messages sent from bridge to client with the format:
    {"type": "event", "event": "<event_name>", "data": {...}}
"""

from __future__ import absolute_import, print_function, unicode_literals

import threading
import time


class EventManager(object):
    """Manages listener registrations and debounced event delivery."""

    def __init__(self, send_func, ctrl=None):
        self._send = send_func
        self._ctrl = ctrl
        self._active_listeners = {}
        self._debounce_timers = {}
        self._lock = threading.Lock()

    def register_clipping_monitor(self, song, threshold=0.99, debounce_ms=500):
        """Watch all track meters for clipping."""
        key = "clipping"
        self._active_listeners[key] = True

        def poll_loop():
            while key in self._active_listeners:
                try:
                    clipping_tracks = []
                    for i, track in enumerate(song.tracks):
                        try:
                            left = track.output_meter_left
                            right = track.output_meter_right
                            if left >= threshold or right >= threshold:
                                clipping_tracks.append({
                                    "track_index": i,
                                    "name": track.name,
                                    "peak_left": round(left, 4),
                                    "peak_right": round(right, 4),
                                })
                        except Exception:
                            pass
                    if clipping_tracks:
                        self._debounced_emit(key, "clipping", {
                            "tracks": clipping_tracks,
                        }, debounce_ms)
                except Exception:
                    pass
                time.sleep(debounce_ms / 1000.0)

        t = threading.Thread(target=poll_loop)
        t.daemon = True
        t.start()

    def register_selection_listener(self, song, debounce_ms=200):
        """Listen for track/scene selection changes."""
        key = "selection"
        self._active_listeners[key] = True

        def on_track_change():
            try:
                selected = song.view.selected_track
                tracks = list(song.tracks)
                idx = -1
                for i, t in enumerate(tracks):
                    if t == selected:
                        idx = i
                        break
                self._debounced_emit(key, "selection_changed", {
                    "track_index": idx,
                    "track_name": selected.name,
                }, debounce_ms)
            except Exception:
                pass

        try:
            song.view.add_selected_track_listener(on_track_change)
        except Exception as e:
            if self._ctrl:
                self._ctrl.log_message("Could not add selection listener: " + str(e))

    def register_transport_listener(self, song):
        """Listen for transport state changes."""
        key = "transport"
        self._active_listeners[key] = True

        def on_playing_change():
            try:
                self._emit("transport_changed", {
                    "is_playing": song.is_playing,
                    "tempo": song.tempo,
                })
            except Exception:
                pass

        try:
            song.add_is_playing_listener(on_playing_change)
        except Exception as e:
            if self._ctrl:
                self._ctrl.log_message("Could not add transport listener: " + str(e))

    def register_project_listener(self, song):
        """Listen for project file path changes (Save As / Open)."""
        key = "project"
        self._active_listeners[key] = True
        # file_path doesn't have a listener in all Live versions — skip if unavailable
        try:
            def on_path_change():
                try:
                    self._emit("project_changed", {
                        "file_path": str(song.file_path) if song.file_path else None,
                    })
                except Exception:
                    pass
            song.add_file_path_listener(on_path_change)
        except (AttributeError, Exception):
            pass

    def unregister_all(self):
        """Stop all listeners."""
        self._active_listeners.clear()

    def _debounced_emit(self, key, event_name, data, debounce_ms):
        with self._lock:
            if key in self._debounce_timers:
                self._debounce_timers[key].cancel()
            timer = threading.Timer(
                debounce_ms / 1000.0,
                self._emit,
                args=(event_name, data),
            )
            self._debounce_timers[key] = timer
            timer.start()

    def _emit(self, event_name, data):
        try:
            self._send({
                "type": "event",
                "event": event_name,
                "data": data,
            })
        except Exception:
            pass


# Module-level state
_manager = None


def subscribe_events(song, events, send_func=None,
                     clipping_threshold=0.99, clipping_debounce_ms=500,
                     selection_debounce_ms=200, ctrl=None):
    """Subscribe to event types."""
    global _manager
    try:
        if _manager is None and send_func is not None:
            _manager = EventManager(send_func, ctrl)
        elif _manager is None:
            raise ValueError("No send function available for event delivery")

        if not isinstance(events, (list, tuple)):
            events = [events]

        for event in events:
            if event == "clipping":
                _manager.register_clipping_monitor(
                    song, clipping_threshold, clipping_debounce_ms)
            elif event == "selection":
                _manager.register_selection_listener(song, selection_debounce_ms)
            elif event == "transport":
                _manager.register_transport_listener(song)
            elif event == "project":
                _manager.register_project_listener(song)

        return {"status": "ok", "subscribed": list(events)}
    except Exception as e:
        if ctrl:
            ctrl.log_message("Error subscribing events: " + str(e))
        raise


def unsubscribe_events(song, ctrl=None):
    """Unsubscribe from all events."""
    global _manager
    try:
        if _manager:
            _manager.unregister_all()
            _manager = None
        return {"status": "ok"}
    except Exception as e:
        if ctrl:
            ctrl.log_message("Error unsubscribing events: " + str(e))
        raise
