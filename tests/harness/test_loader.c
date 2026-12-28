/* 32-bit Windows test host for UnhobbleX PhysXLoader.dll under Wine / Proton.
 * Verifies:
 *  - Loading PhysXLoader.dll from the local directory
 *  - All 18 expected exported symbols (10 Nx* + 8 PhysXPar*)
 *  - NxCreatePhysicsSDK(0x02080300) delegating to local stub PhysXCore.dll
 *  - NxGetPhysicsSDK / NxGetFoundationSDK / NxGetPhysicsSDKAllocator / NxGetUtilLib
 *  - Brief live-thread window for .shm publishing
 *  - Clean NxReleasePhysicsSDK + FreeLibrary detach
 */
#include <windows.h>
#include <stdio.h>

typedef void* (__cdecl *CreateFn)(unsigned, void*, void*, const void*, unsigned*);
typedef void  (__cdecl *ReleaseFn)(void*);
typedef void* (__cdecl *NoArgFn)(void);
typedef const char* (__cdecl *WineVerFn)(void);

int main(void) {
    HMODULE ntdll = GetModuleHandleA("ntdll.dll");
    WineVerFn wv = ntdll ? (WineVerFn)GetProcAddress(ntdll, "wine_get_version") : NULL;
    printf("RUNTIME_WINE=%s\n", wv ? wv() : "native-or-unknown");

    HMODULE m = LoadLibraryA("PhysXLoader.dll");
    if (!m) {
        printf("LOAD_ERROR=%lu\n", (unsigned long)GetLastError());
        return 1;
    }
    printf("LOAD_OK=1\n");

    const char* exports[] = {
        "NxCreateModule",
        "NxCreatePhysicsSDK",
        "NxCreatePhysicsSDKWithID",
        "NxGetCookingLib",
        "NxGetCookingLibWithID",
        "NxGetFoundationSDK",
        "NxGetPhysicsSDK",
        "NxGetPhysicsSDKAllocator",
        "NxGetUtilLib",
        "NxReleasePhysicsSDK",
        "PhysXParBenchRead",
        "PhysXParBenchReset",
        "PhysXParLiquidAttach",
        "PhysXParLiquidCounterNames",
        "PhysXParLiquidCounters",
        "PhysXParLiquidPrewarm",
        "PhysXParLiquidStats",
        "PhysXParLiquidStockSystem",
    };

    int missing = 0;
    for (unsigned i = 0; i < sizeof(exports) / sizeof(exports[0]); i++) {
        FARPROC p = GetProcAddress(m, exports[i]);
        if (!p) {
            printf("EXPORT_MISSING=%s\n", exports[i]);
            missing++;
        }
    }
    printf("EXPORTS_VERIFIED=%u/%u\n",
           (unsigned)(sizeof(exports) / sizeof(exports[0])) - (unsigned)missing,
           (unsigned)(sizeof(exports) / sizeof(exports[0])));

    CreateFn create_fn = (CreateFn)GetProcAddress(m, "NxCreatePhysicsSDK");
    NoArgFn get_sdk = (NoArgFn)GetProcAddress(m, "NxGetPhysicsSDK");
    NoArgFn get_found = (NoArgFn)GetProcAddress(m, "NxGetFoundationSDK");
    NoArgFn get_alloc = (NoArgFn)GetProcAddress(m, "NxGetPhysicsSDKAllocator");
    ReleaseFn rel_fn = (ReleaseFn)GetProcAddress(m, "NxReleasePhysicsSDK");

    unsigned err = 999;
    unsigned desc[8] = { 0x10000, 256, 2048, 0, 0, 32, 0xffffffffu, 0 };
    void* sdk = create_fn ? create_fn(0x02080300, NULL, NULL, desc, &err) : NULL;
    printf("CREATE_SDK=%p ERR=%u\n", sdk, err);
    printf("GET_SDK=%p\n", get_sdk ? get_sdk() : NULL);
    printf("GET_FOUNDATION=%p\n", get_found ? get_found() : NULL);
    printf("GET_ALLOCATOR=%p\n", get_alloc ? get_alloc() : NULL);

    /* Give the loader's live-control thread time to publish its .shm snapshot */
    Sleep(800);

    if (rel_fn && sdk) {
        rel_fn(sdk);
        printf("RELEASE_OK=1\n");
    }

    BOOL freed = FreeLibrary(m);
    printf("FREE_OK=%d\n", freed ? 1 : 0);
    fflush(stdout);
    return (missing == 0 && sdk != NULL && err == 0 && freed) ? 0 : 2;
}
