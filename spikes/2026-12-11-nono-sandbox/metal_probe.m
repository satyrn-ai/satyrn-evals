// Report the Metal facts that llama-server does not log.
//
// This probe is linked against the ggml-metal library from the pinned
// llama.cpp build, so `ggml_has_tensor` is the tensor-API decision that the
// runtime itself makes. Compile it with build_metal_probe.sh.

#import <Foundation/Foundation.h>
#import <Metal/Metal.h>

#include <stdio.h>

#include "ggml-metal-device.h"

static void emit(const char * key, const char * value) {
    printf("probe=%s=%s\n", key, value);
}

static void emit_bool(const char * key, bool value) {
    emit(key, value ? "true" : "false");
}

int main(void) {
    @autoreleasepool {
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        if (device == nil) {
            emit("error", "MTLCreateSystemDefaultDevice returned nil");
            return 1;
        }

        emit("device_name", [[device name] UTF8String]);
        emit("metal4_constant", "5002");

        // Named constants require the macOS 26 SDK. Use the raw family values
        // so the probe reports the same answer on an older SDK.
        const BOOL metal3 = [device supportsFamily:(MTLGPUFamily) 5001];
        const BOOL metal4 = [device supportsFamily:(MTLGPUFamily) 5002];
        emit_bool("supports_family_metal3", metal3);
        emit_bool("supports_family_metal4", metal4);

        ggml_metal_device_t metal = ggml_metal_device_init(0);
        if (metal == NULL) {
            emit("error", "ggml_metal_device_init returned NULL");
            return 1;
        }
        const struct ggml_metal_device_props * props = ggml_metal_device_get_props(metal);
        emit_bool("ggml_has_tensor", props->has_tensor);
        emit_bool("ggml_has_bfloat", props->has_bfloat);
        emit_bool("ggml_has_simdgroup_mm", props->has_simdgroup_mm);
        emit_bool("ggml_use_residency_sets", props->use_residency_sets);
        emit_bool("ggml_use_shared_buffers", props->use_shared_buffers);
        ggml_metal_device_free(metal);

        emit("probe_status", "ok");
        return 0;
    }
}
