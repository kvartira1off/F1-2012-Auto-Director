import time
import ctypes
import cv2
import numpy as np
import mss
import keyboard

# --- НАСТРОЙКИ РЕЖИССЁРА ---
BATTLE_RADIUS_RATIO = 0.030   # Чуть строже радиус поиска (3.0% от ширины экрана)
HOLD_AFTER_BATTLE = 8.0       # Сколько секунд ждать после того, как соперник отъехал
MAX_HOLD_TIME = 40.0          # Максимум секунд на одном пилоте
SWITCH_DELAY = 3.0            # Интервал переключения при поиске (3 секунды)
# ---------------------------

SendInput = ctypes.windll.user32.SendInput
PUL = ctypes.POINTER(ctypes.c_ulong)

class KeyBdInput(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", PUL)]

class HardwareInput(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_ulong), ("wParamL", ctypes.c_short), ("wParamH", ctypes.c_ushort)]

class MouseInput(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", PUL)]

class Input_I(ctypes.Union):
    _fields_ = [("ki", KeyBdInput), ("mi", MouseInput), ("hi", HardwareInput)]

class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("ii", Input_I)]

def press_f3():
    extra = ctypes.c_ulong(0)
    ii_ = Input_I()
    ii_.ki = KeyBdInput(0, 0x3D, 0x0008, 0, ctypes.pointer(extra))
    x = Input(ctypes.c_ulong(1), ii_)
    SendInput(1, ctypes.pointer(x), ctypes.sizeof(x))
    time.sleep(0.1)
    ii_.ki = KeyBdInput(0, 0x3D, 0x0008 | 0x0002, 0, ctypes.pointer(extra))
    x = Input(ctypes.c_ulong(1), ii_)
    SendInput(1, ctypes.pointer(x), ctypes.sizeof(x))

def check_battle(img_bgr, radius_px):
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)

    # Строгий поиск чистого красного (убираем поребрики на трассе за счёт высокой насыщенности S >= 200)
    red1 = cv2.inRange(hsv, np.array([0, 200, 170]), np.array([6, 255, 255]))
    red2 = cv2.inRange(hsv, np.array([174, 200, 170]), np.array([180, 255, 255]))
    red_mask = red1 | red2

    # Строгий поиск чистого жёлтого (отсекаем траву и песок за счёт S >= 200 и узкого тона 22..32)
    yellow_mask = cv2.inRange(hsv, np.array([22, 200, 180]), np.array([32, 255, 255]))

    red_pts = np.column_stack(np.where(red_mask > 0))
    yel_pts = np.column_stack(np.where(yellow_mask > 0))

    # Активная точка должна быть чёткой (не меньше 15 пикселей), жёлтая — не меньше 6
    if len(red_pts) < 15 or len(yel_pts) < 6:
        return False

    # Берём медиану вместо среднего, чтобы случайный пиксель поребрика не сдвигал центр точки
    ry, rx = np.median(red_pts, axis=0)
    distances = np.sqrt((yel_pts[:, 0] - ry) ** 2 + (yel_pts[:, 1] - rx) ** 2)

    return np.sum(distances < radius_px) >= 6

def main():
    active = False
    last_switch_time = 0.0
    battle_start_time = 0.0
    last_battle_seen_time = 0.0

    print("=== Умный режиссёр F1 2012 (v4 ФИКС ПОРЕБРИКОВ) ===")
    print("Нажми F8 в игре, чтобы ВКЛЮЧИТЬ или ВЫКЛЮЧИТЬ.")

    with mss.mss() as sct:
        monitor = sct.monitors[1]
        w, h = monitor["width"], monitor["height"]
        radius_px = int(w * BATTLE_RADIUS_RATIO)

        # Сузили зону захвата строго под миникарту, чтобы не цеплять край дороги
        minimap_area = {
            "left": int(w * 0.03),
            "top": int(h * 0.60),
            "width": int(w * 0.24),
            "height": int(h * 0.30)
        }

        while True:
            if keyboard.is_pressed("f8"):
                active = not active
                state = "ВКЛЮЧЕН" if active else "НА ПАУЗЕ"
                print(f"Статус: {state}")
                battle_start_time = 0.0
                last_battle_seen_time = 0.0
                time.sleep(0.4)

            if active:
                now = time.time()
                screenshot = np.array(sct.grab(minimap_area))
                img_bgr = cv2.cvtColor(screenshot, cv2.COLOR_BGRA2BGR)

                in_battle = check_battle(img_bgr, radius_px)

                if in_battle:
                    if battle_start_time == 0.0:
                        battle_start_time = now
                        print("Борьба! Держу камеру.")
                    
                    last_battle_seen_time = now

                    if now - battle_start_time > MAX_HOLD_TIME:
                        print("Лимит 40 сек — ищу дальше...")
                        press_f3()
                        last_switch_time = now
                        battle_start_time = 0.0
                        last_battle_seen_time = 0.0
                else:
                    if last_battle_seen_time != 0.0 and (now - last_battle_seen_time < HOLD_AFTER_BATTLE):
                        time.sleep(0.15)
                        continue

                    if now - last_switch_time >= SWITCH_DELAY:
                        if battle_start_time != 0.0:
                            print("Борьба кончилась — переключаю.")
                        battle_start_time = 0.0
                        last_battle_seen_time = 0.0
                        press_f3()
                        last_switch_time = now

            time.sleep(0.1)

if __name__ == "__main__":
    main()
