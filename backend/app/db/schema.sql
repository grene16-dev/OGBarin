PRAGMA foreign_keys = ON;

-- NPCs
CREATE TABLE IF NOT EXISTS npcs (
  npc_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  role TEXT NOT NULL,
  personality_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

-- Entities (players, other NPCs, factions later)
CREATE TABLE IF NOT EXISTS entities (
  entity_id TEXT PRIMARY KEY,
  display_name TEXT,
  entity_type TEXT NOT NULL DEFAULT 'player',
  created_at TEXT NOT NULL
);

-- Relationships (npc <-> entity)
CREATE TABLE IF NOT EXISTS relationships (
  npc_id TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  trust INTEGER NOT NULL DEFAULT 0,
  familiarity REAL NOT NULL DEFAULT 0.0,
  affinity REAL NOT NULL DEFAULT 0.0,
  flags_json TEXT NOT NULL DEFAULT '[]',
  last_interaction TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (npc_id, entity_id),
  FOREIGN KEY (npc_id) REFERENCES npcs(npc_id) ON DELETE CASCADE,
  FOREIGN KEY (entity_id) REFERENCES entities(entity_id) ON DELETE CASCADE
);

-- Memories (single table with memory_type)
CREATE TABLE IF NOT EXISTS memories (
  memory_id TEXT PRIMARY KEY,
  npc_id TEXT NOT NULL,
  entity_id TEXT,
  memory_type TEXT NOT NULL,               -- short | working | long
  content TEXT NOT NULL,
  importance REAL NOT NULL DEFAULT 0.5,
  created_at TEXT NOT NULL,
  FOREIGN KEY (npc_id) REFERENCES npcs(npc_id) ON DELETE CASCADE,
  FOREIGN KEY (entity_id) REFERENCES entities(entity_id) ON DELETE SET NULL
);

-- Helpful indexes (speed now + later)
CREATE INDEX IF NOT EXISTS idx_memories_npc_time
  ON memories(npc_id, created_at);

CREATE INDEX IF NOT EXISTS idx_memories_npc_type_time
  ON memories(npc_id, memory_type, created_at);

CREATE INDEX IF NOT EXISTS idx_relationships_npc
  ON relationships(npc_id);
