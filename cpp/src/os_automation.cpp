/**
 * os_automation.cpp — Cross-platform OS control.
 *
 * Platform dispatch:
 *   Windows → Win32 API (SendInput, EnumWindows, GDI screenshot)
 *   macOS   → CoreGraphics / ApplicationServices
 *   Linux   → X11 / xdotool / scrot
 */

#include "os_automation.h"
#include <cstdlib>
#include <sstream>
#include <iostream>
#include <array>
#include <memory>
#include <stdexcept>

#ifdef _WIN32
  #include <windows.h>
  #include <gdiplus.h>
  #pragma comment(lib, "gdiplus.lib")
#elif defined(__APPLE__)
  #include <ApplicationServices/ApplicationServices.h>
#else
  // Linux: use xdotool, scrot via system()
#endif

// ── Helper: run shell command and capture output ───────────────────────────
static std::string shell_exec(const std::string& cmd) {
    std::array<char, 256> buf;
    std::string result;
#ifdef _WIN32
    std::unique_ptr<FILE, decltype(&_pclose)> pipe(_popen(cmd.c_str(), "r"), _pclose);
#else
    std::unique_ptr<FILE, decltype(&pclose)> pipe(popen(cmd.c_str(), "r"), pclose);
#endif
    if (!pipe) return "[error: could not run command]";
    while (fgets(buf.data(), buf.size(), pipe.get()))
        result += buf.data();
    return result;
}

// ── Mouse ──────────────────────────────────────────────────────────────────

bool OsAutomation::mouse_click(int x, int y, bool right_click) {
#ifdef _WIN32
    SetCursorPos(x, y);
    INPUT input[2] = {};
    input[0].type       = INPUT_MOUSE;
    input[0].mi.dwFlags = right_click ? MOUSEEVENTF_RIGHTDOWN : MOUSEEVENTF_LEFTDOWN;
    input[1].type       = INPUT_MOUSE;
    input[1].mi.dwFlags = right_click ? MOUSEEVENTF_RIGHTUP   : MOUSEEVENTF_LEFTUP;
    SendInput(2, input, sizeof(INPUT));
    return true;

#elif defined(__APPLE__)
    CGPoint point = CGPointMake(x, y);
    CGMouseButton btn = right_click ? kCGMouseButtonRight : kCGMouseButtonLeft;
    CGEventType   dn  = right_click ? kCGEventRightMouseDown : kCGEventLeftMouseDown;
    CGEventType   up  = right_click ? kCGEventRightMouseUp   : kCGEventLeftMouseUp;
    CGEventRef ev_dn = CGEventCreateMouseEvent(nullptr, dn, point, btn);
    CGEventRef ev_up = CGEventCreateMouseEvent(nullptr, up, point, btn);
    CGEventPost(kCGHIDEventTap, ev_dn);
    CGEventPost(kCGHIDEventTap, ev_up);
    CFRelease(ev_dn);
    CFRelease(ev_up);
    return true;

#else
    // Linux: xdotool
    std::string btn = right_click ? "3" : "1";
    std::string cmd = "xdotool mousemove " + std::to_string(x) + " " + std::to_string(y)
                    + " click " + btn;
    return system(cmd.c_str()) == 0;
#endif
}

bool OsAutomation::mouse_move(int x, int y) {
#ifdef _WIN32
    SetCursorPos(x, y);
    return true;
#elif defined(__APPLE__)
    CGPoint point = CGPointMake(x, y);
    CGEventRef ev = CGEventCreateMouseEvent(nullptr, kCGEventMouseMoved, point, kCGMouseButtonLeft);
    CGEventPost(kCGHIDEventTap, ev);
    CFRelease(ev);
    return true;
#else
    return system(("xdotool mousemove " + std::to_string(x) + " " + std::to_string(y)).c_str()) == 0;
#endif
}

// ── Keyboard ───────────────────────────────────────────────────────────────

bool OsAutomation::key_press(const std::string& key) {
#ifdef _WIN32
    // Map common key names to virtual key codes
    static const std::unordered_map<std::string, WORD> key_map = {
        {"Enter", VK_RETURN}, {"Tab", VK_TAB}, {"Escape", VK_ESCAPE},
        {"BackSpace", VK_BACK}, {"Delete", VK_DELETE},
        {"ArrowUp", VK_UP}, {"ArrowDown", VK_DOWN},
        {"ArrowLeft", VK_LEFT}, {"ArrowRight", VK_RIGHT},
        {"F5", VK_F5}, {"F12", VK_F12},
        {"Control", VK_CONTROL}, {"Shift", VK_SHIFT}, {"Alt", VK_MENU},
    };
    INPUT input[2] = {};
    WORD vk = 0;
    auto it = key_map.find(key);
    if (it != key_map.end()) {
        vk = it->second;
    } else if (key.size() == 1) {
        vk = VkKeyScanA(key[0]) & 0xFF;
    }
    if (!vk) return false;
    input[0].type       = INPUT_KEYBOARD;
    input[0].ki.wVk     = vk;
    input[1].type       = INPUT_KEYBOARD;
    input[1].ki.wVk     = vk;
    input[1].ki.dwFlags = KEYEVENTF_KEYUP;
    SendInput(2, input, sizeof(INPUT));
    return true;

#elif defined(__APPLE__)
    // Use osascript for key simulation on macOS
    std::string cmd = "osascript -e 'tell application \"System Events\" to key code "
                    + key + "'";
    return system(cmd.c_str()) == 0;

#else
    return system(("xdotool key " + key).c_str()) == 0;
#endif
}

bool OsAutomation::type_text(const std::string& text) {
#ifdef _WIN32
    for (char c : text) {
        INPUT input[2] = {};
        SHORT vk = VkKeyScanA(c);
        input[0].type   = INPUT_KEYBOARD;
        input[0].ki.wVk = vk & 0xFF;
        input[1]        = input[0];
        input[1].ki.dwFlags = KEYEVENTF_KEYUP;
        SendInput(2, input, sizeof(INPUT));
        Sleep(10);
    }
    return true;
#elif defined(__APPLE__)
    std::string escaped = text;
    // Escape single quotes for shell
    size_t pos = 0;
    while ((pos = escaped.find('\'', pos)) != std::string::npos) {
        escaped.replace(pos, 1, "'\\''");
        pos += 4;
    }
    std::string cmd = "osascript -e 'tell application \"System Events\" to keystroke \"" + escaped + "\"'";
    return system(cmd.c_str()) == 0;
#else
    std::string escaped = text;
    size_t pos = 0;
    while ((pos = escaped.find('\'', pos)) != std::string::npos) {
        escaped.replace(pos, 1, "'\\''");
        pos += 4;
    }
    return system(("xdotool type '" + escaped + "'").c_str()) == 0;
#endif
}

// ── Windows / Apps ─────────────────────────────────────────────────────────

bool OsAutomation::focus_window(const std::string& title) {
#ifdef _WIN32
    HWND hwnd = FindWindowA(nullptr, title.c_str());
    if (!hwnd) return false;
    SetForegroundWindow(hwnd);
    return true;
#elif defined(__APPLE__)
    std::string cmd = "osascript -e 'tell application \"" + title + "\" to activate'";
    return system(cmd.c_str()) == 0;
#else
    return system(("xdotool search --name '" + title + "' windowactivate").c_str()) == 0;
#endif
}

std::string OsAutomation::list_windows() {
#ifdef _WIN32
    std::string result;
    EnumWindows([](HWND hwnd, LPARAM lParam) -> BOOL {
        if (!IsWindowVisible(hwnd)) return TRUE;
        char title[256] = {};
        GetWindowTextA(hwnd, title, sizeof(title));
        if (strlen(title) > 0) {
            auto* out = reinterpret_cast<std::string*>(lParam);
            *out += std::string(title) + "\n";
        }
        return TRUE;
    }, reinterpret_cast<LPARAM>(&result));
    return result;
#elif defined(__APPLE__)
    return shell_exec("osascript -e 'tell application \"System Events\" to get name of every process'");
#else
    return shell_exec("xdotool search --name '' getwindowname %@");
#endif
}

// ── Screenshot ─────────────────────────────────────────────────────────────

bool OsAutomation::take_screenshot(const std::string& output_path) {
#ifdef _WIN32
    // GDI+ screenshot
    Gdiplus::GdiplusStartupInput gsi;
    ULONG_PTR token;
    Gdiplus::GdiplusStartup(&token, &gsi, nullptr);
    int w = GetSystemMetrics(SM_CXSCREEN);
    int h = GetSystemMetrics(SM_CYSCREEN);
    HDC screen_dc = GetDC(nullptr);
    HDC mem_dc    = CreateCompatibleDC(screen_dc);
    HBITMAP bitmap = CreateCompatibleBitmap(screen_dc, w, h);
    SelectObject(mem_dc, bitmap);
    BitBlt(mem_dc, 0, 0, w, h, screen_dc, 0, 0, SRCCOPY);
    Gdiplus::Bitmap bmp(bitmap, nullptr);
    CLSID clsid;
    // Save as PNG
    bmp.Save(std::wstring(output_path.begin(), output_path.end()).c_str(), &clsid);
    DeleteObject(bitmap);
    DeleteDC(mem_dc);
    ReleaseDC(nullptr, screen_dc);
    Gdiplus::GdiplusShutdown(token);
    return true;

#elif defined(__APPLE__)
    return system(("screencapture -x " + output_path).c_str()) == 0;

#else
    // Try scrot, then gnome-screenshot, then import (ImageMagick)
    if (system(("scrot '" + output_path + "' 2>/dev/null").c_str()) == 0) return true;
    if (system(("gnome-screenshot -f '" + output_path + "' 2>/dev/null").c_str()) == 0) return true;
    return system(("import -window root '" + output_path + "' 2>/dev/null").c_str()) == 0;
#endif
}

// ── Shell command ───────────────────────────────────────────────────────────

std::string OsAutomation::run_command(const std::string& cmd) {
    // Safety: block obviously dangerous commands
    static const std::vector<std::string> blocked = {
        "rm -rf /", "format c:", "mkfs", "dd if=", ":(){:|:&};:"
    };
    for (auto& b : blocked) {
        if (cmd.find(b) != std::string::npos) {
            return "[BLOCKED: dangerous command]";
        }
    }
    return shell_exec(cmd);
}
