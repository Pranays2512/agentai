/**
 * browser_control.cpp — Chrome DevTools Protocol (CDP) interface.
 *
 * Sends CDP commands to a Chrome instance running with --remote-debugging-port=9222.
 * This is the C++ alternative to Python/Playwright for performance-critical browser ops.
 *
 * Start Chrome with debugging:
 *   chrome --remote-debugging-port=9222 --headless=new
 */

#include "browser_control.h"
#include <iostream>
#include <sstream>
#include <cstdlib>

// ── Minimal HTTP POST to CDP endpoint ─────────────────────────────────────
// For a production build, replace with libcurl or Beast/Asio.

static std::string send_http_post(const std::string& host, int port,
                                   const std::string& path,
                                   const std::string& body)
{
    // Use curl subprocess — zero external deps for prototype
    std::string cmd = "curl -s -X POST "
                    + std::string("http://") + host + ":" + std::to_string(port) + path
                    + " -H 'Content-Type: application/json'"
                    + " -d '" + body + "'";
#ifdef _WIN32
    FILE* pipe = _popen(cmd.c_str(), "r");
#else
    FILE* pipe = popen(cmd.c_str(), "r");
#endif
    if (!pipe) return "";
    char buf[512];
    std::string result;
    while (fgets(buf, sizeof(buf), pipe)) result += buf;
#ifdef _WIN32
    _pclose(pipe);
#else
    pclose(pipe);
#endif
    return result;
}

BrowserControl::BrowserControl(const std::string& host, int port)
    : cdp_host_(host), cdp_port_(port) {}

bool BrowserControl::navigate(const std::string& url) {
    std::string body = R"({"id":1,"method":"Page.navigate","params":{"url":")" + url + R"("}})";
    std::string resp = send_http_post(cdp_host_, cdp_port_, "/json", body);
    return !resp.empty();
}

bool BrowserControl::screenshot(const std::string& output_path) {
    // CDP: Page.captureScreenshot
    std::string body = R"({"id":2,"method":"Page.captureScreenshot","params":{"format":"png"}})";
    std::string resp = send_http_post(cdp_host_, cdp_port_, "/json", body);
    if (resp.empty()) return false;

    // Extract base64 data and decode to file (using python for decode, no external deps)
    // In production: decode inline with a base64 lib
    std::string extract_cmd = "python3 -c \""
        "import json,base64,sys;"
        "d=json.loads(sys.stdin.read());"
        "open('" + output_path + "','wb').write(base64.b64decode(d['result']['data']))"
        "\" <<< '" + resp + "'";
    return system(extract_cmd.c_str()) == 0;
}

bool BrowserControl::evaluate_js(const std::string& expression, std::string& out_result) {
    std::string body = R"({"id":3,"method":"Runtime.evaluate","params":{"expression":")"
                     + expression + R"(","returnByValue":true}})";
    out_result = send_http_post(cdp_host_, cdp_port_, "/json", body);
    return !out_result.empty();
}

std::string BrowserControl::get_page_text() {
    std::string result;
    evaluate_js("document.body.innerText", result);
    return result;
}

bool BrowserControl::click_element(const std::string& selector) {
    std::string js = "document.querySelector('" + selector + "').click()";
    std::string out;
    return evaluate_js(js, out);
}

bool BrowserControl::fill_input(const std::string& selector, const std::string& value) {
    std::string js = "document.querySelector('" + selector + "').value='" + value + "'";
    std::string out;
    return evaluate_js(js, out);
}
