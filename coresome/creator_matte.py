"""Private editing primitive. Keep RGB values unmodified outside the selected feather."""
def composite(source,generated,alpha):
    import numpy as np
    if (source.dtype!=np.uint8 or source.ndim!=3 or source.shape[-1]!=3 or source.shape!=generated.shape
            or source.shape[:2]!=alpha.shape or not np.isfinite(alpha).all() or not np.isfinite(generated).all()
            or np.min(alpha)<0 or np.max(alpha)>1):
        raise ValueError("Invalid replacement or mask")
    out=source.copy()
    selected=alpha>0
    mix=alpha[selected,None].astype(np.float32)
    out[selected]=np.rint(generated[selected]*mix+source[selected]*(1.-mix)).clip(0,255).astype(np.uint8)
    return out


def temporal_mattes(frames,predict,check):
    """Three-frame median only in the uncertainty band. Preserve confident moving edges."""
    import numpy as np
    masks=[]
    for frame in frames:
        check()
        matte=np.asarray(predict(frame),dtype=np.float32)/255
        if matte.shape!=frame.shape[:2] or np.mean(matte)>.97 or np.mean(matte)<.001:
            raise ValueError("Lost foreground subject")
        masks.append(matte)
    for i,mask in enumerate(masks):
        if i and i+1<len(masks):
            median=np.median([masks[i-1],mask,masks[i+1]],axis=0)
            mask=mask+(median-mask)*(mask*(1-mask)*2)
        yield np.clip((mask-.035)/.93,0,1)
