import React, { FC, useCallback, useEffect, useState } from "react";
import { callable, definePlugin, toaster } from "@decky/api";
import {
  ButtonItem,
  DropdownItem,
  PanelSection,
  PanelSectionRow,
  SliderField,
  ToggleField,
} from "@decky/ui";
import { FaMicrochip } from "react-icons/fa";

interface GameEntry {
  id: string;
  app_id: number;
  name: string;
  title: string;
  dir: string;
  store: string;
  installed: boolean;
  state: string;
  start_enabled: boolean;
  start_threads: number;
  startup_mode: "off" | "exact" | "plus" | "max";
  effects: number | null;
  core_ok: boolean;
  core_text: string;
  running: boolean;
  added: boolean;
  has_backup: boolean;
  setup_incomplete: boolean;
  overlay: string;
}

interface LiveSession {
  session: string;
  game: number;
  game_name: string;
  mode: string;
  modes: string[];
  threads: number;
  limit: number;
  locked: boolean;
  frames: number;
  parallel_calls: number;
}

const listGames = callable<[], { ok: boolean; loader_path: string | null; loader_ready: boolean; games: GameEntry[] }>("list_games");
const installGame = callable<[string, boolean, string, boolean], { ok: boolean; game: GameEntry }>("install_game");
const removeGame = callable<[string, boolean, boolean], { ok: boolean; game: GameEntry }>("remove_game");
const setThreads = callable<[string, number, boolean], { ok: boolean; game: GameEntry }>("set_threads");
const setMode = callable<[string, string], { ok: boolean; mode: string; game: GameEntry }>("set_mode");
const getLiveStatus = callable<[], { ok: boolean; sessions: LiveSession[]; error?: string }>("get_live_status");
const setLiveControl = callable<[string, string | null, number | null], { ok: boolean; session: LiveSession }>("set_live_control");

const MODE_OPTIONS = [
  { data: "off", label: "Original (Single-threaded)" },
  { data: "exact", label: "UnhobbleX (Multithreaded)" },
  { data: "plus", label: "UnhobbleX+ (Enhanced)" },
];

const Content: FC = () => {
  const [games, setGames] = useState<GameEntry[]>([]);
  const [loaderReady, setLoaderReady] = useState<boolean>(true);
  const [sessions, setSessions] = useState<LiveSession[]>([]);
  const [busy, setBusy] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [gRes, lRes] = await Promise.all([listGames(), getLiveStatus()]);
      if (gRes.ok) {
        setGames(gRes.games);
        setLoaderReady(gRes.loader_ready);
      }
      if (lRes.ok) {
        setSessions(lRes.sessions);
      }
    } catch (err) {
      console.error("UnhobbleX-Linux refresh failed:", err);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 3000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const runAction = async (label: string, fn: () => Promise<void>) => {
    setBusy(label);
    try {
      await fn();
      await refresh();
    } catch (err) {
      toaster.toast({ title: "UnhobbleX-Linux", body: String(err) });
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <PanelSection title="Live Control">
        {sessions.length === 0 ? (
          <PanelSectionRow>
            <div style={{ fontSize: "12px", opacity: 0.75 }}>
              No running PhysX game detected. Launch a configured game to adjust mode and threads live.
            </div>
          </PanelSectionRow>
        ) : (
          sessions.map((s) => (
            <React.Fragment key={s.session}>
              <PanelSectionRow>
                <div style={{ fontSize: "13px" }}>
                  <strong>{s.game_name}</strong> — Mode: <code>{s.mode}</code> | Threads: <code>{s.threads}/{s.limit}</code>
                  <div style={{ fontSize: "11px", opacity: 0.75 }}>
                    Frames: {s.frames} | Parallel calls: {s.parallel_calls}{s.locked ? " | Locked" : ""}
                  </div>
                </div>
              </PanelSectionRow>
              <PanelSectionRow>
                <DropdownItem
                  label="Live Mode"
                  disabled={s.locked || busy !== null}
                  rgOptions={MODE_OPTIONS.filter((o) => s.modes.length === 0 || s.modes.includes(o.data))}
                  selectedOption={s.mode}
                  onChange={(opt) =>
                    runAction("live-mode-" + s.session, async () => {
                      await setLiveControl(s.session, String(opt.data), null);
                    })
                  }
                />
              </PanelSectionRow>
              <PanelSectionRow>
                <SliderField
                  label="Live Threads"
                  value={s.threads}
                  min={2}
                  max={Math.max(2, Math.min(32, s.limit || 16))}
                  step={1}
                  showValue
                  disabled={s.locked || busy !== null}
                  onChange={(val) =>
                    runAction("live-threads-" + s.session, async () => {
                      await setLiveControl(s.session, null, val);
                    })
                  }
                />
              </PanelSectionRow>
            </React.Fragment>
          ))
        )}
      </PanelSection>

      <PanelSection title="Detected PhysX Games">
        {!loaderReady && (
          <PanelSectionRow>
            <div style={{ fontSize: "12px", color: "#f59e0b" }}>
              PhysXLoader.dll not found. Run scripts/build-loader-linux.sh or unhobblex-linux --fetch-official.
            </div>
          </PanelSectionRow>
        )}
        {games.length === 0 ? (
          <PanelSectionRow>
            <div style={{ fontSize: "12px", opacity: 0.75 }}>
              No supported PhysX games found in your Steam libraries.
            </div>
          </PanelSectionRow>
        ) : (
          games.map((g) => {
            const desc = g.installed
              ? "Installed (" + g.store + ") • " + (g.start_enabled ? g.start_threads + " threads" : "Original PhysX")
              : "Not installed (" + g.store + ")";
            return (
              <React.Fragment key={g.id}>
                <PanelSectionRow>
                  <ToggleField
                    label={g.title}
                    description={desc}
                    checked={g.installed && g.start_enabled}
                    disabled={g.running || busy !== null || (!g.installed && !loaderReady)}
                    onChange={(checked) =>
                      runAction("toggle-" + g.id, async () => {
                        if (!g.installed && checked) {
                          await installGame(g.id, true, "simple", true);
                          toaster.toast({ title: "UnhobbleX-Linux", body: "Installed for " + g.title });
                        } else if (g.installed) {
                          await setThreads(g.id, g.start_threads || 4, checked);
                        }
                      })
                    }
                  />
                </PanelSectionRow>

                {g.installed && (
                  <>
                    <PanelSectionRow>
                      <DropdownItem
                        label="Startup Mode"
                        disabled={g.running || busy !== null}
                        rgOptions={MODE_OPTIONS}
                        selectedOption={g.startup_mode}
                        onChange={(opt) =>
                          runAction("mode-" + g.id, async () => {
                            await setMode(g.id, String(opt.data));
                          })
                        }
                      />
                    </PanelSectionRow>

                    <PanelSectionRow>
                      <SliderField
                        label="CPU Threads"
                        value={g.start_threads || 4}
                        min={1}
                        max={32}
                        step={1}
                        showValue
                        disabled={g.running || busy !== null}
                        onChange={(val) =>
                          runAction("threads-" + g.id, async () => {
                            await setThreads(g.id, val, true);
                          })
                        }
                      />
                    </PanelSectionRow>

                    <PanelSectionRow>
                      <ButtonItem
                        layout="below"
                        disabled={g.running || busy !== null}
                        onClick={() =>
                          runAction("remove-" + g.id, async () => {
                            await removeGame(g.id, false, true);
                            toaster.toast({ title: "UnhobbleX-Linux", body: "Restored original files for " + g.title });
                          })
                        }
                      >
                        Restore / Rollback Original Files
                      </ButtonItem>
                    </PanelSectionRow>
                  </>
                )}
              </React.Fragment>
            );
          })
        )}
      </PanelSection>
    </>
  );
};

export default definePlugin(() => ({
  name: "UnhobbleX-Linux",
  titleView: <div>UnhobbleX-Linux</div>,
  content: <Content />,
  icon: <FaMicrochip />,
  onDismount() {},
}));
