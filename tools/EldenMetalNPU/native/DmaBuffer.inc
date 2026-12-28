// SPDX-License-Identifier: BSD-2-Clause-Patent
// Included by the isolated --shared-dma build before prepareSmmu().
// Reserve the tail of the IOVA window for data. Never rebuild live tables,
// import arbitrary process memory, or map the RPC descriptor to a client.
IOBufferMemoryDescriptor *panelBuffer;
uint8_t *panelBytes;
static_assert(kInvokeBytes==28u*1024*1024);
static_assert(ELDEN_MAP_OFFSET+ELDEN_MAP_LENGTH==sm8750cdsp::smmu::kWindowBytes);
static_assert((elden_pd::attributes(ELDEN_MAP_OFFSET,sm8750cdsp::smmu::kDescPageCoherent)&
               elden_pd::xn)==elden_pd::xn);

bool preparePanel() {
    panelBuffer=IOBufferMemoryDescriptor::inTaskWithPhysicalMask(
        kernel_task,IOOptionBits(kIODirectionInOut)|IOOptionBits(kIOMemoryKernelUserShared),
        ELDEN_MAP_LENGTH,0x0000000fffffc000ull);
    if (!panelBuffer || panelBuffer->getLength()!=ELDEN_MAP_LENGTH ||
        panelBuffer->prepare()!=kIOReturnSuccess) return false;
    panelBytes=static_cast<uint8_t *>(panelBuffer->getBytesNoCopy());
    if (!panelBytes || (uintptr_t(panelBytes)&16383)) return false;
    memset(panelBytes,0,ELDEN_MAP_LENGTH);
    cleanToPoc(panelBytes,ELDEN_MAP_LENGTH);
    return true;
}
