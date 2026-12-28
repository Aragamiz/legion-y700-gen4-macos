// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "Dma.h"

// This is one allocation in the two IOMMUs. Conversion shaders operate on
// the application's original buffers and on the HMX descriptor, never on a
// staged copy. The command queue and the DMA lease serialize reuse.
namespace elden::compute {
static NSString *panelSource=@R"msl(
#include <metal_stdlib>
using namespace metal;
struct Limits { uint n,m,k,first,gpu,scalar,kind,offset,parts,kt,nt,xt; };
struct Block { half scale; char q[32]; };
kernel void prepare_panel(constant Limits &s [[buffer(0)]],
                          device const half *w [[buffer(1)]],
                          device const half *x [[buffer(2)]],
                          device half *panel [[buffer(3)]],
                          uint i [[thread_position_in_grid]]) {
    uint j=i/1024, r=i%1024/64*2+i%2, c=i%64/2;
    half value=0;
    if (i<s.xt*1024) {
        uint row=j/s.kt*32+r,k=j%s.kt*32+c+s.offset;
        if (row<s.n && k<s.k) {
            uint ix=row*s.k+k;
            value=s.scalar==2 ? x[ix] : half(((device const float *)x)[ix]);
        }
    } else {
        j-=s.xt;
        uint col=s.first+j/s.kt*32+c, k=j%s.kt*32+r+s.offset;
        if (col<s.m && k<s.k) {
            if (s.kind) value=w[col*s.k+k];
            else {
                device const Block &b=((device const Block *)w)[(col*s.k+k)/32];
                value=b.scale*half(b.q[k%32]);
            }
        }
    }
    panel[i+(i<s.xt*1024 ? 0 : 524288-s.xt*1024)]=value;
}
// One SIMD group per row. Only the checked prefix contributes to
// the error norm. Every candidate component is checked for NaN/Inf.
// The output stays inside this submission until the guard passes.
kernel void store_panel(constant Limits &s [[buffer(0)]],device const half *panel [[buffer(1)]],
                        device float *y [[buffer(2)]],device float4 *rowStats [[buffer(3)]],
                        uint r [[threadgroup_position_in_grid]],uint lane [[thread_index_in_threadgroup]]) {
    if (r>=s.n) return;
    float error=0,norm=0,peak=0;
    uint bad=0;
    for (uint c=lane;c<1024 && c+s.first<s.m;c+=32) {
        uint slot=(r/32*s.nt+c/32)*1024+(r&30)*32+(c&31)*2+(r&1);
        float value=0;
        for (uint part=0;part<s.parts;part++) {
            half h=panel[part*2097152+1572864+slot];
            bad|=uint((as_type<ushort>(h)&0x7c00)==0x7c00);
            value+=float(h);
        }
        uint ix=r*s.m+s.first+c;
        if (s.first+c<s.gpu) {
            float ref=y[ix];
            float delta=abs(value-ref);
            bad|=uint((as_type<uint>(ref)&0x7f800000)==0x7f800000);
            error+=delta*delta;
            norm+=ref*ref;
            peak=max(peak,delta);
        } else y[ix]=value;
    }
    float4 stats=float4(simd_sum(norm),simd_sum(error),simd_max(peak),simd_sum(float(bad)));
    if (!lane) rowStats[r]=stats;
}
)msl";

struct Conversion {
    AdrenoDevice *device=nil;
    id<MTLBuffer> packet=nil;
    AdrenoComputePipeline *pack=nil,*store=nil;
    explicit Conversion(AdrenoDevice *d):device(d) {
        auto &io=elden::dmaSession();
        if (!io.open()) return;
        auto data=reinterpret_cast<void *>(io.address);
        packet=[d newBufferWithBytesNoCopy:data length:io.length options:MTLResourceStorageModeShared deallocator:nil];
        if (!packet || packet.contents!=data) return;
        NSError *error=nil;
        auto lib=[d newLibraryWithSource:panelSource options:nil error:&error];
        auto build=[&](NSString *name) -> AdrenoComputePipeline * {
            auto f=[lib newFunctionWithName:name];
            return f ? (AdrenoComputePipeline *)[d newComputePipelineStateWithFunction:f error:nil] : nil;
        };
        pack=build(@"prepare_panel");
        store=build(@"store_panel");
        fprintf(stderr,"DMA Metal alias=%u pack=%u store=%u %.200s\n",packet.contents==data,!!pack,!!store,error.localizedDescription.UTF8String?:"");
    }
};
static Conversion &conversion(AdrenoDevice *device) {
    static Conversion session(device);
    return session;
}
static void prepareConversion(Recording &rec,Segment &s,const StageArguments &original,bool vectorTest=false) {
    if (!elden::dmaRequested() || (!elden::ringRequested() && s.product.depth>tile)) return;
    auto &transfer=conversion(rec.device);
    if (rec.device!=transfer.device || !transfer.pack || !transfer.store || transfer.store.threadExecutionWidth<32) return;
    auto &p=s.product;
    const bool queue=elden::dmaSession().queued;
    unsigned count=1;
    if (queue) {
        count=vectorTest ? (p.columns+tile-1)/tile : s.balance->partition(p);
        if (!count) return;
        if (!vectorTest) s.balance->trim(p,count);
        s.packets=count;
    }
    s.conversion=rec.upkeep.allocate(32*count+count*p.rows*16);
    const uint64_t stats=s.conversion.address+32*count;
    for (unsigned slot=0;slot<count;slot++) {
        const unsigned parts=Balance::chunks(p);
        unsigned first=p.first+slot/parts*tile, offset=slot%parts*tile;
        unsigned kt=queue ? std::min(tile,p.depth-offset)/32 : 32;
        unsigned nt=queue ? (std::min(tile,p.columns-first)+31)/32 : 32;
        unsigned mt=queue ? (p.rows+31)/32 : 16;
        const bool repeat=queue && parts==1 && slot!=0 && !std::getenv("ELDEN_REPACK");
        s.geometry[slot]=eldenTilePlan(mt,nt,kt) | (repeat ? ELDEN_QREUSE : 0);
        auto gpu=rec.device->_gpu;
        auto encode=[&](bool write,bool skipX=false,bool skipW=false) {
            const unsigned xt=skipX ? 0 : mt*kt;
            const uint32_t limits[]={p.rows,p.columns,p.depth,first,p.gpuColumns,p.scalar,
                                     unsigned(p.format),offset,parts,kt,nt,xt};
            auto config=rec.upkeep.copy(limits,sizeof limits);
            auto pipe=write ? transfer.store : transfer.pack;
            auto cb=adreno::begin(gpu,VK_COMMAND_BUFFER_LEVEL_PRIMARY,nullptr);
            if (!cb) {rec.failWithoutMemoryFor(@"DMA conversion");return cb;}
            rec.upkeep.retain(cb);
            StageArguments args=original;
            args.setAddress(config.address,sizeof limits,0);
            unsigned base=write ? slot-slot%parts : slot;
            args.setAddress(transfer.packet.gpuAddress+base*ELDEN_DMA_BYTES,
                            ELDEN_DMA_BYTES*(write ? parts : 1),write ? 1 : 3);
            if (write) {
                args.setAddress(original.buffer(3).address(),original.buffer(3).bytes(),2);
                args.setAddress(stats+slot*p.rows*16,p.rows*16,3);
            }
            shader::Grid grid{};
            uint32_t shared[shader::imageblockMemory+1]={};
            const StageArguments::Rest kernel={.grid=&grid,.threadgroup=shared};
            uint64_t table=args.write(rec.upkeep,pipe->_kernel,kernel);
            vkCmdBindPipeline(cb,VK_PIPELINE_BIND_POINT_COMPUTE,pipe->_pipeline);
            vkCmdPushConstants(cb,gpu->layout,VK_SHADER_STAGE_ALL,shader::recordAddressOffset(shader::Stage::Compute),sizeof table,&table);
            adreno::Dispatch d{};
            d.threadgroups[0]=write ? p.rows : (xt+(skipW ? 0 : nt*kt))*8;
            d.threadgroups[1]=d.threadgroups[2]=1;
            d.threadsPerThreadgroup[0]=write ? 32 : 128;
            d.threadsPerThreadgroup[1]=d.threadsPerThreadgroup[2]=1;
            uint64_t addr=s.conversion.address+32*slot+(write ? 16 : 0);
            adreno::writeTimestamp(cb,addr,false);
            adreno::dispatch(cb,d);
            adreno::writeTimestamp(cb,addr+8,true);
            Barrier all;
            all.add(everyUnit,everyUnit);
            record(cb,all);
            if (vkEndCommandBuffer(cb)!=VK_SUCCESS) rec.failWithoutMemoryFor(@"DMA commands");
            return cb;
        };
        if (queue) {
            s.prepares[slot]=encode(false,repeat);
            if (!slot && parts==1 && s.adjacent && !std::getenv("ELDEN_REPACK")) {
                s.reuseX=encode(false,true);
                if (count==1) s.reuseW=encode(false,false,true);
            }
            if (!vectorTest && (slot+1)%parts==0) s.stores[slot]=encode(true);
        } else {
            s.pack=encode(false);
            s.store=encode(true);
        }
    }
}
} // namespace elden::compute
#include "BatchGPU.inc"
