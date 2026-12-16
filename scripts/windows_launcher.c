// Portable package entry point for cross builds using the Windows embeddable runtime.
#define UNICODE
#include <windows.h>
#include <wchar.h>

int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, LPSTR args, int show) {
    wchar_t path[32768];
    wchar_t command[] = L"pythonw.exe -I -B -m digitalpinyin";
    STARTUPINFOW startup = {sizeof(startup)};
    PROCESS_INFORMATION process = {0};
    DWORD length = GetModuleFileNameW(NULL, path, 32768);
    if (length && length < 32730 && wcsrchr(path, L'\\')) {
        wcscpy(wcsrchr(path, L'\\'), L"\\runtime\\pythonw.exe");
        if (CreateProcessW(path, command, NULL, NULL, FALSE, 0, NULL, NULL, &startup, &process)) {
            CloseHandle(process.hProcess);
            CloseHandle(process.hThread);
            return 0;
        }
    }
    MessageBoxW(NULL, L"Please extract the complete DigitalPinyin folder before launching.",
                L"DigitalPinyin", MB_ICONERROR);
    return 1;
}
