import { AnimatePresence, motion } from 'framer-motion';
import {
  BarChart3,
  Bell,
  Bot,
  CheckCheck,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  GitCompare,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Search,
  Settings,
  Sparkles,
  User,
  X,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAppContext } from '../../context/AppContext';
import { useAirQuality } from '../../hooks/useAirQuality';
import { useAuth } from '../../hooks/useAuth';
import { useStations } from '../../hooks/useStations';
import type { AppNotification } from '../../types/user';
import { formatRelativeAge } from '../../utils/dateUtils';
import { BrandLogo } from '../common/BrandLogo';
import { DemoModeBanner } from '../common/DemoModeBanner';

const NAV_ITEMS = [
  { label: 'Overview', to: '/dashboard', icon: LayoutDashboard, end: true },
  { label: 'Live Air Map', to: '/dashboard/map', icon: MapPin, end: false },
  { label: 'Clear Air Window', to: '/dashboard/clear-air-window', icon: Sparkles, end: false },
  { label: 'Nearby Locations', to: '/dashboard/nearby', icon: GitCompare, end: false },
  { label: 'Air Quality Analytics', to: '/dashboard/analytics', icon: BarChart3, end: false },
  { label: 'Personal Air Assistant', to: '/dashboard/assistant', icon: Bot, end: false },
  { label: 'Settings', to: '/dashboard/settings', icon: Settings, end: false },
];

export function DashboardLayout() {
  const { selectedLocationId, setSelectedLocationId, demoMode } = useAppContext();
  const { locations } = useStations();
  const { notifications: fetchedNotifications } = useAirQuality(selectedLocationId);
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [localReadIds, setLocalReadIds] = useState<string[]>([]);

  const searchRef = useRef<HTMLDivElement>(null);
  const notifRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) {
        setSearchOpen(false);
      }
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
      if (profileRef.current && !profileRef.current.contains(e.target as Node)) {
        setProfileOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const notifications: AppNotification[] = fetchedNotifications.map((n) => ({
    ...n,
    read: n.read || localReadIds.includes(n.id),
  }));
  const unreadCount = notifications.filter((n) => !n.read).length;

  const markAllRead = () => {
    setLocalReadIds(notifications.map((n) => n.id));
  };

  const filteredLocations = locations.filter(
    (loc) =>
      loc.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      loc.region.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const currentLocation = locations.find((l) => l.locationId === selectedLocationId);

  const handleSignOut = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="min-h-screen bg-[#F7FAFC] text-[#183448] flex flex-col">
      {/* Top Navigation */}
      <header className="sticky top-0 z-40 h-16 border-b border-[#E3EBF0] bg-white/90 backdrop-blur-xl px-4 lg:px-6 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setMobileMenuOpen(true)}
            className="lg:hidden rounded-lg p-2 text-[#183448] hover:bg-[#EAF4FA] hover:text-[#183448] transition"
            aria-label="Open navigation menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <BrandLogo to="/dashboard" />
        </div>

        {/* Location Search & Selector */}
        <div className="hidden md:flex items-center gap-3 flex-1 max-w-xl mx-4">
          <div ref={searchRef} className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#718493]" />
            <input
              type="text"
              value={searchQuery}
              onFocus={() => setSearchOpen(true)}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setSearchOpen(true);
              }}
              placeholder="Search monitoring locations..."
              className="w-full rounded-xl border border-[#E3EBF0] bg-white pl-9 pr-3 py-2 text-xs text-[#183448] placeholder:text-[#718493] focus:border-[#397FA8] focus:outline-none transition"
              aria-label="Search monitoring locations"
            />
            {searchOpen && (
              <div className="absolute left-0 right-0 mt-1.5 rounded-xl border border-[#E3EBF0] bg-white shadow-2xl py-1.5 z-50 max-h-60 overflow-y-auto">
                {filteredLocations.length === 0 ? (
                  <p className="px-3.5 py-2 text-xs text-[#718493]">
                    No matching locations found.
                  </p>
                ) : (
                  filteredLocations.map((loc) => (
                    <button
                      key={loc.locationId}
                      type="button"
                      onClick={() => {
                        setSelectedLocationId(loc.locationId);
                        setSearchQuery('');
                        setSearchOpen(false);
                      }}
                      className={`w-full text-left px-3.5 py-2 text-xs flex items-center justify-between hover:bg-[#EAF4FA] transition ${
                        loc.locationId === selectedLocationId ? 'text-[#183448]' : 'text-[#183448]'
                      }`}
                    >
                      <span className="font-medium">{loc.name}</span>
                      <span className="text-[11px] text-[#718493]">{loc.region}</span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>

          <div className="relative">
            <select
              value={selectedLocationId}
              onChange={(e) => setSelectedLocationId(e.target.value)}
              aria-label="Current location selector"
              className="appearance-none rounded-xl border border-[#E3EBF0] bg-white pl-3 pr-8 py-2 text-xs font-medium text-[#183448] focus:border-[#397FA8] focus:outline-none cursor-pointer"
            >
              {locations.map((loc) => (
                <option key={loc.locationId} value={loc.locationId}>
                  {loc.name}
                </option>
              ))}
            </select>
            <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#718493]" />
          </div>
        </div>

        {/* Right Controls: Notifications & Profile */}
        <div className="flex items-center gap-2">
          {/* Notifications */}
          <div ref={notifRef} className="relative">
            <button
              type="button"
              onClick={() => setNotifOpen((prev) => !prev)}
              className="relative rounded-xl border border-[#E3EBF0] bg-white p-2 text-[#183448] hover:border-[#397FA8]/50 hover:text-[#183448] transition"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 flex h-4 w-4 items-center justify-center rounded-full bg-[#397FA8] text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </button>

            <AnimatePresence>
              {notifOpen && (
                <motion.div
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: 8 }}
                  className="absolute right-0 mt-2 w-80 sm:w-96 rounded-2xl border border-[#E3EBF0] bg-white shadow-2xl z-50 overflow-hidden"
                >
                  <div className="px-4 py-3 border-b border-[#E3EBF0] flex items-center justify-between">
                    <div>
                      <h3 className="text-xs font-semibold text-[#183448]">Notifications</h3>
                      <p className="text-[11px] text-[#718493]">
                        {demoMode ? 'Sample Demo Events' : 'AWS Backend Events'}
                      </p>
                    </div>
                    {unreadCount > 0 && (
                      <button
                        type="button"
                        onClick={markAllRead}
                        className="inline-flex items-center gap-1 text-[11px] text-[#183448] hover:underline"
                      >
                        <CheckCheck className="h-3.5 w-3.5" />
                        Mark all read
                      </button>
                    )}
                  </div>
                  <div className="max-h-80 overflow-y-auto divide-y divide-slate-200">
                    {notifications.length === 0 ? (
                      <p className="p-4 text-xs text-[#718493] text-center">
                        No notifications available.
                      </p>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          onClick={() =>
                            setLocalReadIds((prev) => (prev.includes(n.id) ? prev : [...prev, n.id]))
                          }
                          className={`p-3.5 cursor-pointer hover:bg-[#EAF4FA] transition ${
                            !n.read ? 'bg-[#397FA8]/5' : ''
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-[#183448]">{n.title}</span>
                            <span className="text-[10px] text-[#718493] shrink-0">
                              {formatRelativeAge(n.timestamp)}
                            </span>
                          </div>
                          <p className="text-xs text-[#183448] mt-1 leading-relaxed">
                            {n.message}
                          </p>
                        </div>
                      ))
                    )}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>

          {/* User Profile */}
          <div ref={profileRef} className="relative">
            <button
              type="button"
              onClick={() => setProfileOpen((prev) => !prev)}
              className="flex items-center gap-2 rounded-xl border border-[#E3EBF0] bg-white px-2.5 py-1.5 text-xs hover:border-[#397FA8]/50 transition"
              aria-label="User profile menu"
            >
              <div className="flex h-6 w-6 items-center justify-center rounded-lg bg-[#397FA8]/15 text-[#183448]">
                <User className="h-3.5 w-3.5" />
              </div>
              <span className="hidden sm:inline font-medium text-[#183448] max-w-[110px] truncate">
                {user?.name || 'Demo Evaluator'}
              </span>
              <ChevronDown className="h-3.5 w-3.5 text-[#718493]" />
            </button>

            <AnimatePresence>
              {profileOpen && (
                <motion.div
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: 8 }}
                  className="absolute right-0 mt-2 w-56 rounded-2xl border border-[#E3EBF0] bg-white shadow-2xl z-50 p-2"
                >
                  <div className="px-3 py-2 border-b border-[#E3EBF0]">
                    <p className="text-xs font-semibold text-[#183448] truncate">
                      {user?.name || 'Demo Evaluator'}
                    </p>
                    <p className="text-[11px] text-[#718493] truncate">
                      {user?.authMode === 'cognito' ? 'Amazon Cognito' : 'Demo Access Session'}
                    </p>
                  </div>
                  <Link
                    to="/dashboard/settings"
                    onClick={() => setProfileOpen(false)}
                    className="mt-1 flex items-center gap-2 rounded-xl px-3 py-2 text-xs text-[#183448] hover:bg-[#EAF4FA] hover:text-[#183448] transition"
                  >
                    <Settings className="h-3.5 w-3.5" />
                    Settings & Preferences
                  </Link>
                  <button
                    type="button"
                    onClick={handleSignOut}
                    className="w-full flex items-center gap-2 rounded-xl px-3 py-2 text-xs text-[#EB5757] hover:bg-[#EB5757]/10 transition"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Sign Out
                  </button>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      </header>

      <div className="flex flex-1 min-h-0">
        {/* Desktop Collapsible Sidebar */}
        <aside
          className={`hidden lg:flex flex-col border-r border-[#E3EBF0] bg-white transition-all duration-200 shrink-0 ${
            sidebarCollapsed ? 'w-20' : 'w-64'
          }`}
        >
          <div className="flex-1 py-5 px-3 space-y-1.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  title={sidebarCollapsed ? item.label : undefined}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                      isActive
                        ? 'bg-[#397FA8]/12 text-[#183448] border border-[#397FA8]/30 shadow-[0_0_20px_-8px_rgba(57,127,168,0.5)]'
                        : 'text-[#183448] hover:bg-[#EAF4FA] hover:text-[#183448] border border-transparent'
                    }`
                  }
                >
                  <Icon className="h-4.5 w-4.5 shrink-0" />
                  {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
                </NavLink>
              );
            })}
          </div>

          <div className="p-3 border-t border-[#E3EBF0]">
            <button
              type="button"
              onClick={() => setSidebarCollapsed((c) => !c)}
              className="w-full flex items-center justify-center gap-2 rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] py-2 text-xs text-[#718493] hover:text-[#183448] hover:border-[#E3EBF0] transition"
              aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            >
              {sidebarCollapsed ? (
                <ChevronRight className="h-4 w-4" />
              ) : (
                <>
                  <ChevronLeft className="h-4 w-4" />
                  <span>Collapse Sidebar</span>
                </>
              )}
            </button>
          </div>
        </aside>

        {/* Mobile Drawer */}
        <AnimatePresence>
          {mobileMenuOpen && (
            <div className="fixed inset-0 z-50 lg:hidden flex">
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                onClick={() => setMobileMenuOpen(false)}
                className="fixed inset-0 bg-black/65 backdrop-blur-sm"
              />
              <motion.div
                initial={{ x: -280 }}
                animate={{ x: 0 }}
                exit={{ x: -280 }}
                transition={{ type: 'spring', damping: 26, stiffness: 260 }}
                className="relative w-72 max-w-[85vw] bg-white border-r border-[#E3EBF0] flex flex-col z-10 p-4"
              >
                <div className="flex items-center justify-between pb-4 border-b border-[#E3EBF0]">
                  <BrandLogo to="/dashboard" />
                  <button
                    type="button"
                    onClick={() => setMobileMenuOpen(false)}
                    className="rounded-lg p-1.5 text-[#718493] hover:text-[#183448]"
                    aria-label="Close navigation menu"
                  >
                    <X className="h-5 w-5" />
                  </button>
                </div>

                {/* Mobile Location Selector */}
                <div className="py-3 border-b border-[#E3EBF0]">
                  <label className="block text-[11px] uppercase tracking-wider text-[#718493] mb-1.5">
                    Selected Location
                  </label>
                  <select
                    value={selectedLocationId}
                    onChange={(e) => setSelectedLocationId(e.target.value)}
                    className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
                  >
                    {locations.map((loc) => (
                      <option key={loc.locationId} value={loc.locationId}>
                        {loc.name}
                      </option>
                    ))}
                  </select>
                </div>

                <nav className="flex-1 py-4 space-y-1">
                  {NAV_ITEMS.map((item) => {
                    const Icon = item.icon;
                    return (
                      <NavLink
                        key={item.to}
                        to={item.to}
                        end={item.end}
                        onClick={() => setMobileMenuOpen(false)}
                        className={({ isActive }) =>
                          `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                            isActive
                              ? 'bg-[#397FA8]/15 text-[#183448] border border-[#397FA8]/30'
                              : 'text-[#183448] hover:bg-[#EAF4FA] hover:text-[#183448]'
                          }`
                        }
                      >
                        <Icon className="h-4 w-4" />
                        <span>{item.label}</span>
                      </NavLink>
                    );
                  })}
                </nav>
              </motion.div>
            </div>
          )}
        </AnimatePresence>

        {/* Main Content */}
        <main className="flex-1 min-w-0 atmospheric-grid overflow-y-auto">
          <div className="max-w-7xl mx-auto p-4 sm:p-6 lg:p-8 space-y-6">
            {demoMode && <DemoModeBanner />}
            {currentLocation && (
              <div className="md:hidden flex items-center justify-between text-xs text-[#718493] px-1">
                <span>Location: <strong className="text-[#183448]">{currentLocation.name}</strong></span>
                <span>{currentLocation.region}</span>
              </div>
            )}
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
