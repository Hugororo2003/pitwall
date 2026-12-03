/** Shapes of the JSON served by the backend (backend/server/session.py). */

export interface Weather {
  air_temp: number | null;
  track_temp: number | null;
  humidity: number | null;
  pressure: number | null;
  rainfall: boolean;
  wind_speed: number | null;
  wind_direction: number | null;
}

export interface Row {
  pos: number | null;
  no: number;
  code: string;
  team: string;
  colour: string | null; // "#rrggbb"
  gap: number | string | null;
  int: number | string | null;
  last: number | null; // seconds
  best: number | null;
  lap: number;
  tyre: string | null; // SOFT | MEDIUM | HARD | INTERMEDIATE | WET | UNKNOWN
  age: number | null;
  new: boolean | null;
  stops: number;
  in_pit: boolean;
  retired: boolean;
}

export interface RaceControl {
  ts: string;
  lap: number | null;
  category: string;
  flag: string | null;
  message: string;
  message_es?: string | null;
  category_es?: string | null;
  flag_es?: string | null;
}

export interface Session {
  name: string;
  country: string;
  year: number;
  lap: number;
  total_laps: number | null;
  track_status: string;
  weather: Weather;
}

export interface Replay {
  speed: number | 'max' | null;
  paused: boolean;
  offset_seconds: number;
  finished: boolean;
  error: string | null;
}

export interface AlertItem {
  id: string;
  type: string;
  priority: 'alta' | 'media' | 'baja';
  drivers: number[];
  lap: number;
  text: string;
  timestamp: string | null;
}

export interface Snapshot {
  session: Session | null;
  tower: Row[];
  race_control: RaceControl[];
  alerts: AlertItem[];
  replay: Replay;
}

export interface RaceSession {
  session_key: number;
  year: number;
  country: string;
  location: string;
  circuit: string;
  date_start: string;
}
