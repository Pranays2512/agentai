/**
 * ipc_server.cpp — TCP socket server, newline-delimited JSON protocol.
 * Cross-platform: POSIX (Linux/macOS) with Winsock2 fallback for Windows.
 */

#include "ipc_server.h"
#include "os_automation.h"
#include "browser_control.h"

#include <iostream>
#include <sstream>
#include <stdexcept>
#include <thread>
#include <cstring>

#ifdef _WIN32
  #include <winsock2.h>
  #include <ws2tcpip.h>
  #pragma comment(lib, "ws2_32.lib")
  using sock_t = SOCKET;
  #define INVALID_SOCK INVALID_SOCKET
  #define CLOSE_SOCK(s) closesocket(s)
#else
  #include <sys/socket.h>
  #include <netinet/in.h>
  #include <arpa/inet.h>
  #include <unistd.h>
  using sock_t = int;
  #define INVALID_SOCK (-1)
  #define CLOSE_SOCK(s) close(s)
#endif

// Minimal JSON helpers (no external dependency)
static std::string json_str(const std::string& key, const std::string& val) {
    return "\"" + key + "\":\"" + val + "\"";
}
static std::string json_bool(const std::string& key, bool val) {
    return "\"" + key + "\":" + (val ? "true" : "false");
}
static std::string json_obj(std::initializer_list<std::string> fields) {
    std::string out = "{";
    bool first = true;
    for (auto& f : fields) {
        if (!first) out += ",";
        out += f;
        first = false;
    }
    return out + "}";
}

static std::string extract_json_str(const std::string& json, const std::string& key) {
    auto pos = json.find("\"" + key + "\"");
    if (pos == std::string::npos) return "";
    auto colon = json.find(':', pos);
    if (colon == std::string::npos) return "";
    auto q1 = json.find('"', colon + 1);
    if (q1 == std::string::npos) return "";
    auto q2 = json.find('"', q1 + 1);
    if (q2 == std::string::npos) return "";
    return json.substr(q1 + 1, q2 - q1 - 1);
}

// ── Dispatcher ─────────────────────────────────────────────────────────────

std::string dispatch(const std::string& json_in,
                     OsAutomation& os_mod,
                     BrowserControl& browser_mod)
{
    std::string type   = extract_json_str(json_in, "type");
    std::string action = extract_json_str(json_in, "action_type");
    std::string target = extract_json_str(json_in, "target");
    std::string value  = extract_json_str(json_in, "value");

    try {
        // ── OS actions ────────────────────────────────────────────────────
        if (action == "OS_CMD") {
            std::string out = os_mod.run_command(target);
            return json_obj({json_bool("success", true), json_str("output", out)});
        }

        if (action == "MOUSE_CLICK") {
            // target = "x,y"
            int x = 0, y = 0;
            sscanf(target.c_str(), "%d,%d", &x, &y);
            bool ok = os_mod.mouse_click(x, y);
            return json_obj({json_bool("success", ok), json_str("output", "Mouse click at " + target)});
        }

        if (action == "KEY_PRESS") {
            bool ok = os_mod.key_press(value.empty() ? target : value);
            return json_obj({json_bool("success", ok), json_str("output", "Key pressed: " + target)});
        }

        if (action == "WINDOW_FOCUS") {
            bool ok = os_mod.focus_window(target);
            return json_obj({json_bool("success", ok), json_str("output", "Focused: " + target)});
        }

        if (action == "SCREENSHOT") {
            std::string path = target.empty() ? "screenshot.png" : target;
            bool ok = os_mod.take_screenshot(path);
            return json_obj({json_bool("success", ok), json_str("output", path)});
        }

        if (action == "LIST_WINDOWS") {
            std::string list = os_mod.list_windows();
            return json_obj({json_bool("success", true), json_str("output", list)});
        }

        // ── Type fallback (OS-level keyboard typing) ───────────────────────
        if (action == "TYPE_OS") {
            bool ok = os_mod.type_text(value);
            return json_obj({json_bool("success", ok), json_str("output", "Typed: " + value)});
        }

        // ── Browser CDP actions (alternative to Python/Playwright) ─────────
        if (action == "CDP_NAVIGATE") {
            bool ok = browser_mod.navigate(target);
            return json_obj({json_bool("success", ok), json_str("output", "Navigated: " + target)});
        }

        if (action == "CDP_SCREENSHOT") {
            bool ok = browser_mod.screenshot(target.empty() ? "page.png" : target);
            return json_obj({json_bool("success", ok), json_str("output", "Screenshot saved")});
        }

        // ── Unknown ────────────────────────────────────────────────────────
        return json_obj({
            json_bool("success", false),
            json_str("error", "Unknown action: " + action)
        });

    } catch (const std::exception& e) {
        return json_obj({
            json_bool("success", false),
            json_str("error", std::string(e.what()))
        });
    }
}

// ── IpcServer ──────────────────────────────────────────────────────────────

IpcServer::IpcServer(const std::string& host, int port, HandlerFn handler)
    : host_(host), port_(port), handler_(std::move(handler)) {}

void IpcServer::run(std::atomic<bool>& running) {
#ifdef _WIN32
    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
#endif

    sock_t server_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (server_fd == INVALID_SOCK) throw std::runtime_error("socket() failed");

    int opt = 1;
#ifdef _WIN32
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, (char*)&opt, sizeof(opt));
#else
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
#endif

    sockaddr_in addr{};
    addr.sin_family      = AF_INET;
    addr.sin_port        = htons(port_);
    addr.sin_addr.s_addr = inet_addr(host_.c_str());

    if (bind(server_fd, (sockaddr*)&addr, sizeof(addr)) < 0)
        throw std::runtime_error("bind() failed on port " + std::to_string(port_));

    listen(server_fd, 5);

    while (running) {
        sockaddr_in client_addr{};
        socklen_t   client_len = sizeof(client_addr);
        sock_t client_fd = accept(server_fd, (sockaddr*)&client_addr, &client_len);
        if (client_fd == INVALID_SOCK) continue;

        // Handle each client in a thread
        std::thread([this, client_fd]() {
            handle_client(client_fd);
        }).detach();
    }

    CLOSE_SOCK(server_fd);
#ifdef _WIN32
    WSACleanup();
#endif
}

void IpcServer::handle_client(sock_t client_fd) {
    char buf[4096];
    std::string leftover;

    while (true) {
        int n = recv(client_fd, buf, sizeof(buf) - 1, 0);
        if (n <= 0) break;
        buf[n] = '\0';
        leftover += buf;

        size_t pos;
        while ((pos = leftover.find('\n')) != std::string::npos) {
            std::string line = leftover.substr(0, pos);
            leftover = leftover.substr(pos + 1);
            if (line.empty()) continue;

            std::string response = handler_(line) + "\n";
            send(client_fd, response.c_str(), (int)response.size(), 0);
        }
    }
    CLOSE_SOCK(client_fd);
}
