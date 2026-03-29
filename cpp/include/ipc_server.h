#pragma once
#include <string>
#include <functional>
#include <atomic>

// Forward declarations
class OsAutomation;
class BrowserControl;

// Dispatch function (defined in ipc_server.cpp)
std::string dispatch(const std::string& json_in,
                     OsAutomation& os_mod,
                     BrowserControl& browser_mod);

#ifdef _WIN32
  #include <winsock2.h>
  using sock_t = SOCKET;
#else
  using sock_t = int;
#endif

class IpcServer {
public:
    using HandlerFn = std::function<std::string(const std::string&)>;

    IpcServer(const std::string& host, int port, HandlerFn handler);
    void run(std::atomic<bool>& running);

private:
    void handle_client(sock_t client_fd);

    std::string host_;
    int         port_;
    HandlerFn   handler_;
};
