cmake_minimum_required(VERSION 3.20)
project(agentai_os CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# ── Sources ────────────────────────────────────────────────────────────────
add_executable(agentai_os
    src/main.cpp
    src/ipc_server.cpp
    src/os_automation.cpp
    src/browser_control.cpp
)

target_include_directories(agentai_os PRIVATE include)

# ── Platform-specific libs ─────────────────────────────────────────────────
if(WIN32)
    target_link_libraries(agentai_os PRIVATE ws2_32 gdiplus)
    target_compile_definitions(agentai_os PRIVATE _WIN32_WINNT=0x0601)
elseif(APPLE)
    find_library(APP_SERVICES ApplicationServices REQUIRED)
    find_library(CORE_GRAPHICS CoreGraphics REQUIRED)
    target_link_libraries(agentai_os PRIVATE ${APP_SERVICES} ${CORE_GRAPHICS})
else()
    # Linux: pthreads (for std::thread)
    find_package(Threads REQUIRED)
    target_link_libraries(agentai_os PRIVATE Threads::Threads)
    # X11 is used via xdotool/scrot at runtime — no link needed
endif()

# ── Compiler warnings ──────────────────────────────────────────────────────
if(MSVC)
    target_compile_options(agentai_os PRIVATE /W3)
else()
    target_compile_options(agentai_os PRIVATE -Wall -Wextra -Wpedantic)
endif()

# ── Install ────────────────────────────────────────────────────────────────
install(TARGETS agentai_os DESTINATION bin)

message(STATUS "AgentAI OS module configured for ${CMAKE_SYSTEM_NAME}")
