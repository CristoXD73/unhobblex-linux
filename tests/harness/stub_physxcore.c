/* Minimal 32-bit stub PhysXCore.dll for automated Wine/Proton loader testing.
 * Exports the Np* entry points that UnhobbleX's PhysXLoader.dll resolves and
 * provides a safe dummy SDK vtable so processor probing and release succeed.
 */
#include <windows.h>
#include <stdio.h>

typedef unsigned (__stdcall *VtableFn)(void);

static unsigned __stdcall dummy_vfn(void) { return 0; }

static void* g_vtable[64];
typedef struct { void** vtbl; unsigned magic; } StubSDK;
static StubSDK g_sdk_obj;
static StubSDK* g_active_sdk = NULL;
static int g_dummy_foundation = 0x464F554E;
static int g_dummy_alloc = 0x414C4C4F;
static int g_dummy_util = 0x5554494C;

static void init_vtable(void) {
    for (int i = 0; i < 64; i++) g_vtable[i] = (void*)dummy_vfn;
    g_sdk_obj.vtbl = g_vtable;
    g_sdk_obj.magic = 0x50585344; /* 'PXSD' */
}

__declspec(dllexport) void* __cdecl NpCreatePhysicsSDK(unsigned ver, void* alloc, void* stream, const void* desc, unsigned* err) {
    (void)alloc; (void)stream; (void)desc;
    init_vtable();
    g_active_sdk = &g_sdk_obj;
    if (err) *err = 0;
    printf("[stub PhysXCore.dll] NpCreatePhysicsSDK(ver=0x%08x) -> %p\n", ver, (void*)g_active_sdk);
    fflush(stdout);
    return (void*)g_active_sdk;
}

__declspec(dllexport) int __cdecl NpReleasePhysicsSDK(void* sdk) {
    printf("[stub PhysXCore.dll] NpReleasePhysicsSDK(sdk=%p)\n", sdk);
    fflush(stdout);
    if (sdk == (void*)g_active_sdk) g_active_sdk = NULL;
    return 0;
}

__declspec(dllexport) void* __cdecl NpGetPhysicsSDK(void)          { return (void*)g_active_sdk; }
__declspec(dllexport) void* __cdecl NpGetFoundationSDK(void)       { return (void*)&g_dummy_foundation; }
__declspec(dllexport) void* __cdecl NpGetPhysicsSDKAllocator(void) { return (void*)&g_dummy_alloc; }
__declspec(dllexport) void* __cdecl NpGetUtilLib(void)             { return (void*)&g_dummy_util; }

/* Also export Nx* names for completeness */
__declspec(dllexport) void* __cdecl NxCreatePhysicsSDK(unsigned ver, void* alloc, void* stream, const void* desc, unsigned* err) {
    return NpCreatePhysicsSDK(ver, alloc, stream, desc, err);
}
__declspec(dllexport) int __cdecl NxReleasePhysicsSDK(void* sdk) { return NpReleasePhysicsSDK(sdk); }

BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID res) {
    (void)h; (void)res;
    if (reason == DLL_PROCESS_ATTACH) init_vtable();
    return TRUE;
}
