import React, { useEffect, useState } from 'react';
import { Image } from 'lucide-react';
import { fetchFileBlob } from '../api';

export default function ProductPhoto({
  src,
  alt,
  className,
  fallbackClassName,
  iconClassName = 'h-4 w-4',
  fallbackLabel,
}) {
  const [failedSrc, setFailedSrc] = useState(null);
  const [displaySrc, setDisplaySrc] = useState(null);

  useEffect(() => {
    let active = true;
    let objectUrl;
    const protectedSrc = src?.startsWith('/uploads/attachments/')
      ? `/api/agent/legacy-uploads/${encodeURIComponent(src.split('/').pop())}`
      : src;
    if (!src || (!src.startsWith('/api/agent/uploads/') && protectedSrc === src)) {
      setDisplaySrc(src);
      return () => {};
    }

    setDisplaySrc(null);
    fetchFileBlob(protectedSrc)
      .then((blob) => {
        if (active) {
          objectUrl = URL.createObjectURL(blob);
          setDisplaySrc(objectUrl);
        }
      })
      .catch(() => {
        if (active) setFailedSrc(src);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [src]);

  if (!src || failedSrc === src) {
    return (
      <div className={fallbackClassName} aria-hidden="true">
        <Image className={iconClassName} />
        {fallbackLabel && <span className="text-[10px] font-medium">{fallbackLabel}</span>}
      </div>
    );
  }

  if (!displaySrc) {
    return <div className={fallbackClassName} aria-hidden="true"><Image className={iconClassName} /></div>;
  }

  return (
    <img
      src={displaySrc}
      alt={alt}
      className={className}
      loading="lazy"
      decoding="async"
      onError={() => setFailedSrc(src)}
    />
  );
}
