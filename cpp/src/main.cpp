/**
 * AgentAI — C++ OS Automation Server
 *
 * Listens on TCP port 7701 for JSON commands from the Java orchestrator.
 * Executes low-level OS actions: mouse, keyboard, window focus, screenshots.
 *
 * Protocol: newline-delimited JSON (same as Python IPC server)
 *
 * Compile:
 *   cmake -B build && cmake --build build
 * Run:
 *   ./build/agentai_os
 */

#include "ipc_server.h"
#include "os_automation.h"
#include "browser_control.h"
#include <iostream>
#include <string>
#include <csignal>
#include <atomic>

static std::atomic<bool> g_running{true};

void signal_handler(int) {
    g_running = false;
}

int main(int argc, char* argv[]) {
    std::signal(SIGINT,  signal_handler);
    std::signal(SIGTERM, signal_handler);

    std::string host = "127.0.0.1";
    int port = 7701;

    // Parse args
    for (int i = 1; i < argc - 1; ++i) {
        std::string arg = argv[i];
        if (arg == "--port") port = std::stoi(argv[i + 1]);
        if (arg == "--host") host = argv[i + 1];
    }

    std::cout << "[agentai-os] C++ OS Automation Server" << std::endl;
    std::cout << "[agentai-os] Listening on " << host << ":" << port << std::endl;

    OsAutomation   os_module;
    BrowserControl browser_module;

    IpcServer server(host, port, [&](const std::string& json_in) -> std::string {
        return dispatch(json_in, os_module, browser_module);
    });

    server.run(g_running);

    std::cout << "[agentai-os] Shutdown complete." << std::endl;
    return 0;
}
