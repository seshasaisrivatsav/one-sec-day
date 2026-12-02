"""Optional GPU scaling/tone mapping, with the reference graph as fallback."""
def candidate(args,stream,w,h,video,allow_hdr=False):
    if (stream.get('sample_aspect_ratio') or '1:1') not in {'1:1','0:1','N/A'}:return None
    if any(s.get('rotation',0) for s in (stream.get('side_data_list') or [])):return None
    transfer=stream.get('color_transfer');hdr=transfer in {'smpte2084','arib-std-b67'}
    if hdr and not allow_hdr:return None
    if not hdr and (stream.get('width'),stream.get('height'))==(w,h):return None
    result=list(args);index=result.index('-filter_complex');graph=result[index+1]
    if hdr:
        if '-hwaccel' in result:
            pos=result.index('-hwaccel');del result[pos:pos+2]
        result[0:0]=['-init_hw_device','vulkan=media:0','-filter_hw_device','media']
        prefix=f"[0:{stream['index']}]setpts=PTS-STARTPTS,fps=30,format=p010le,hwupload,libplacebo=w={w}:h={h}:force_original_aspect_ratio=decrease:force_divisible_by=2:format=yuv420p:colorspace=bt709:color_primaries=bt709:color_trc=bt709:tonemapping=hable,hwdownload,format=yuv420p"
    elif '-hwaccel' in result:
        pos=result.index('-hwaccel');result[pos+2:pos+2]=['-hwaccel_output_format','cuda']
        prefix=f"[0:{stream['index']}]setpts=PTS-STARTPTS,scale_cuda=w={w}:h={h}:format=yuv420p:interp_algo=bicubic:force_original_aspect_ratio=decrease:force_divisible_by=2,hwdownload,format=yuv420p,fps=30"
    else:return None
    replacement=prefix+f',pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1'
    result[result.index('-filter_complex')+1]=graph.replace(video,replacement,1)
    return result
