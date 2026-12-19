#define UNICODE
#define _UNICODE
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

int wmain(void) {
    wchar_t root[32768];
    DWORD len = GetModuleFileNameW(NULL, root, 32768);
    if (!len || len >= 32768 || !wcsrchr(root, L'\\')) return 1;
    *wcsrchr(root, L'\\') = 0;
    if (!SetCurrentDirectoryW(root)) return 1;
    SetConsoleTitleW(L"SmartSched - Om Kawate");
    STARTUPINFOW info = {0};
    info.cb = sizeof(info);
    PROCESS_INFORMATION proc = {0};
    wchar_t cmd[] = L"python\\python.exe -E -s -B portable_start.py";
    DWORD result = 1;
    if (CreateProcessW(L".\\python\\python.exe",cmd,NULL,NULL,FALSE,0,NULL,NULL,&info,&proc)) {
        CloseHandle(proc.hThread);
        SetConsoleCtrlHandler(NULL, TRUE);
        WaitForSingleObject(proc.hProcess, INFINITE);
        GetExitCodeProcess(proc.hProcess, &result);
        CloseHandle(proc.hProcess);
    } else {
        wprintf(L"Could not start bundled Python. Extract the entire folder. Error %lu\n",GetLastError());
    }
    if (result) {
        wprintf(L"SmartSched stopped. Press Enter to close.\n");
        getchar();
    }
    return (int)result;
}
