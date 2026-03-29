#pragma once
#include <string>
#include <vector>
#include <unordered_map>

class OsAutomation {
public:
    // Mouse
    bool mouse_click(int x, int y, bool right_click = false);
    bool mouse_move(int x, int y);

    // Keyboard
    bool key_press(const std::string& key);
    bool type_text(const std::string& text);

    // Windows / Applications
    bool        focus_window(const std::string& title);
    std::string list_windows();

    // Screen
    bool take_screenshot(const std::string& output_path);

    // Shell
    std::string run_command(const std::string& cmd);
};
