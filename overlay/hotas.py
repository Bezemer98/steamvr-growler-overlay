"""Read controller button presses without capturing input or creating a window."""

from ctypes import byref, create_string_buffer
from dataclasses import asdict, dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class Button:
    name: str
    guid: str
    path: str
    control: str
    index: int
    direction: int = 0

    @property
    def label(self):
        if self.control == "button":
            return f"{self.name} · Button {self.index + 1}"
        directions = {1: "up", 2: "right", 4: "down", 8: "left",
                      3: "up-right", 6: "down-right", 12: "down-left", 9: "up-left"}
        return f"{self.name} · Hat {self.index + 1} {directions[self.direction]}"


def binding_path(profile: Path) -> Path:
    return profile.with_name("hotas.local.json")


def load_binding(path: Path) -> Button | None:
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    button = Button(**data)
    if (not all(isinstance(value, str) for value in (button.name, button.guid, button.path))
            or not button.guid or type(button.index) is not int or not 0 <= button.index <= 255
            or type(button.direction) is not int
            or (button.control, button.direction) not in {
                ("button", 0), *(("hat", value) for value in (1, 2, 3, 4, 6, 8, 9, 12))
            }):
        raise ValueError("Invalid HOTAS binding")
    return button


def save_binding(path: Path, button: Button) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(asdict(button), ensure_ascii=True), encoding="utf-8")
    temporary.replace(path)


class Controllers:
    def __init__(self):
        import sdl2 as sdl

        self.sdl = sdl
        self.devices = {}
        self.hats = {}
        self.held = set()
        self.event = sdl.SDL_Event()
        sdl.SDL_SetHint(sdl.SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, b"1")
        if sdl.SDL_InitSubSystem(sdl.SDL_INIT_JOYSTICK) != 0:
            raise RuntimeError(sdl.SDL_GetError().decode(errors="replace"))
        for index in range(sdl.SDL_NumJoysticks()):
            self._open(index)

    def _open(self, index):
        sdl = self.sdl
        handle = sdl.SDL_JoystickOpen(index)
        if not handle:
            return
        instance = sdl.SDL_JoystickInstanceID(handle)
        if instance in self.devices:
            sdl.SDL_JoystickClose(handle)
            return
        guid = create_string_buffer(33)
        sdl.SDL_JoystickGetGUIDString(sdl.SDL_JoystickGetGUID(handle), guid, len(guid))
        name = (sdl.SDL_JoystickName(handle) or b"USB controller").decode(errors="replace")
        path = (sdl.SDL_JoystickPath(handle) or b"").decode(errors="replace")
        self.devices[instance] = handle, name, guid.value.decode(), path
        for index in range(sdl.SDL_JoystickNumButtons(handle)):
            if sdl.SDL_JoystickGetButton(handle, index):
                self.held.add((instance, index))
        for hat in range(sdl.SDL_JoystickNumHats(handle)):
            self.hats[instance, hat] = sdl.SDL_JoystickGetHat(handle, hat)

    def presses(self):
        sdl, event = self.sdl, self.event
        # SDL supplies press edges even when a tap happens between relay polls.
        for _ in range(256):
            if not sdl.SDL_PollEvent(byref(event)):
                break
            if event.type == sdl.SDL_JOYDEVICEADDED:
                self._open(event.jdevice.which)
            elif event.type == sdl.SDL_JOYDEVICEREMOVED:
                instance = event.jdevice.which
                device = self.devices.pop(instance, None)
                if device:
                    sdl.SDL_JoystickClose(device[0])
                self.hats = {key: value for key, value in self.hats.items() if key[0] != instance}
                self.held = {key for key in self.held if key[0] != instance}
            elif event.type == sdl.SDL_JOYBUTTONDOWN:
                device = self.devices.get(event.jbutton.which)
                key = event.jbutton.which, event.jbutton.button
                if device and key not in self.held:
                    self.held.add(key)
                    yield Button(*device[1:], "button", event.jbutton.button)
            elif event.type == sdl.SDL_JOYBUTTONUP:
                self.held.discard((event.jbutton.which, event.jbutton.button))
            elif event.type == sdl.SDL_JOYHATMOTION:
                hat = event.jhat
                key = hat.which, hat.hat
                previous = self.hats.get(key, 0)
                self.hats[key] = hat.value
                device = self.devices.get(hat.which)
                if device and hat.value and hat.value != previous:
                    yield Button(*device[1:], "hat", hat.hat, hat.value)

    def matches(self, bound, pressed):
        if (bound.guid, bound.name, bound.control, bound.index, bound.direction) != (
            pressed.guid, pressed.name, pressed.control, pressed.index, pressed.direction
        ):
            return False
        if bound.path and bound.path == pressed.path:
            return True
        # Some drivers omit the path or change it when a controller moves ports.
        # Fall back only when that model identifies exactly one connected device.
        return sum(device[1:3] == (bound.name, bound.guid) for device in self.devices.values()) == 1

    def close(self):
        for device in self.devices.values():
            self.sdl.SDL_JoystickClose(device[0])
        self.devices.clear()
        self.sdl.SDL_QuitSubSystem(self.sdl.SDL_INIT_JOYSTICK)
