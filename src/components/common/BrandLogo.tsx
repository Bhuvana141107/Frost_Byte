import { Wind } from 'lucide-react';
import { Link } from 'react-router-dom';

interface BrandLogoProps {
  to?: string;
  compact?: boolean;
}

export function BrandLogo({ to = '/', compact = false }: BrandLogoProps) {
  return (
    <Link to={to} className="inline-flex items-center gap-2.5 group focus:outline-none">
      <div className="relative flex h-9 w-9 items-center justify-center rounded-xl bg-[#EAF4FA] border border-[#B9DFEA] transition-colors duration-200 group-hover:bg-[#DCEDF8]">
        <Wind className="h-5 w-5 text-[#397FA8]" />
      </div>
      {!compact && (
        <div className="flex flex-col leading-none">
          <span className="font-semibold tracking-tight text-[#183448] text-sm sm:text-base">
            CLEAR AIR <span className="text-[#397FA8]">WINDOW</span>
          </span>
          <span className="text-[10px] uppercase tracking-[0.14em] text-[#718493] mt-0.5">
            Winter Air Intelligence
          </span>
        </div>
      )}
    </Link>
  );
}
