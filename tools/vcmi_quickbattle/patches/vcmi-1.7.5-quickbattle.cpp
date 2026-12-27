/*
 * vcmi_quickbattle.cpp — offline headless battle-only quick-combat harness for VCMI 1.7.5.
 *
 * LOCAL PATCH (GPL-2.0-or-later, derived from VCMI server/client sources). Not redistributed.
 * See patches/README.md for build/run commands.
 *
 * Input (stdin if "-" or a file path): JSON, either
 *   BattleOnlyModeStartInfo-shaped:
 *     {"selectedTerrain":"dirt","selectedTown":"any",
 *      "slots":[{"selectedHero":"orrin","selectedArmy":[{"amount":10,"type":"archangel"},...],
 *                "primSkillLevel":[0,0,0,0],"secSkillLevel":[...],"artifacts":{},"spells":[],
 *                "warMachines":false,"spellBook":true}, {...}]}
 *   or the compact form used by tools/vcmi_quickbattle:
 *     {"sideA":[[13,10]],"sideB":[[1,100]],"heroA":{"attack":0,"defense":0},"heroB":{...}}
 *
 * Output (stdout): {"winner":"A"|"B"|"draw","rounds":N,"aliveA":X,"aliveB":Y,
 *                   "stacksA":[...],"stacksB":[...]}
 */
#include "StdInc.h"
#include <iostream>
#include <fstream>
#include <sstream>
#include <memory>
#include <algorithm>
#include <deque>
#include <map>
#include <functional>
#include <chrono>
#include <thread>

#include "lib/VCMIDirs.h"
#include "lib/GameLibrary.h"
#include "lib/CConfigHandler.h"
#include "lib/StartInfo.h"
#include "lib/CRandomGenerator.h"
#include "lib/logging/CLogger.h"
#include "lib/logging/CBasicLogConfigurator.h"
#include "lib/filesystem/Filesystem.h"
#include "lib/gameState/CGameState.h"
#include "lib/LoadProgress.h"
#include "lib/callback/GameRandomizer.h"
#include "lib/mapping/CMap.h"
#include "lib/mapping/CMapInfo.h"
#include "lib/mapping/CMapEditManager.h"
#include "lib/mapping/CMapService.h"
#include "lib/mapping/MapFormat.h"
#include "lib/CSkillHandler.h"
#include "lib/entities/hero/CHeroHandler.h"
#include "lib/entities/hero/CHeroClass.h"
#include "lib/mapObjectConstructors/CObjectClassesHandler.h"
#include "lib/mapObjectConstructors/AObjectTypeHandler.h"
#include "lib/mapObjects/CGHeroInstance.h"
#include "lib/mapObjects/CGTownInstance.h"
#include "lib/mapObjects/army/CArmedInstance.h"
#include "lib/callback/EditorCallback.h"
#include "lib/callback/CBattleGameInterface.h"
#include "lib/callback/CBattleCallback.h"
#include "lib/callback/IClient.h"
#include "lib/callback/IBattleCallback.h"
#include "lib/callback/CGameInterface.h"
#include "lib/callback/IGameEventsReceiver.h"
#include "lib/callback/IGameInfoCallback.h"
#include "lib/battle/CPlayerBattleCallback.h"
#include "lib/battle/IBattleState.h"
#include "lib/battle/BattleInfo.h"
#include "lib/battle/BattleAction.h"
#include "lib/battle/BattleLayout.h"
#include "lib/networkPacks/PacksForServer.h"
#include "lib/networkPacks/PacksForClientBattle.h"
#include "lib/serializer/JsonSerializer.h"
#include "lib/json/JsonParser.h"
#include "lib/json/JsonNode.h"
#include "lib/texts/MetaString.h"
#include "lib/CPlayerState.h"
#include "lib/CStack.h"

#include "server/CGameHandler.h"
#include "server/IGameServer.h"
#include "server/queries/BattleQueries.h"
#include "server/battles/BattleProcessor.h"

#include <vcmi/events/EventBus.h>

#include "AI/BattleAI/BattleAI.h"

VCMI_LIB_NAMESPACE_END

namespace
{

class HeadlessGameServer : public IGameServer
{
	EServerState state = EServerState::LOBBY;
public:
	// Packs the server applies to the client-side gamestate are applied to gs by
	// CGameHandler::sendAndApply -> applyPack -> gh->gs->apply(pack).
	// The harness passes cpacks straight to the gh's own gamestate and client visitor.
	std::function<void(CPackForClient &)> onPack;
	void setState(EServerState value) override { state = value; }
	EServerState getState() const override { return state; }
	bool isPlayerHost(const PlayerColor & color) const override { return true; }
	bool hasPlayerAt(PlayerColor player, GameConnectionID connectionID) const override { return true; }
	bool hasBothPlayersAtSameConnection(PlayerColor left, PlayerColor right) const override { return true; }
	void applyPack(CPackForClient & pack) override { if (onPack) onPack(pack); }
	void sendPack(CPackForClient & pack, GameConnectionID connectionID) override {}
};

/// Minimal IClient which queues AI battle actions for the main loop to feed into CGameHandler.
class HeadlessClient : public IClient
{
public:
	CGameHandler * gh = nullptr;
	GameConnectionID conn = GameConnectionID::FIRST_CONNECTION;
	std::deque<std::pair<PlayerColor, std::shared_ptr<CPackForServer>>> queue;
	bool sendFailed = false;

	std::optional<BattleAction> makeSurrenderRetreatDecision(PlayerColor player, const BattleID & battleID, const BattleStateInfoForRetreat & battleState) override
	{
		return std::nullopt;
	}
	int sendRequest(const CPackForServer & request, PlayerColor player, bool waitTillRealize) override
	{
		static uint32_t counter = 0;
		// shallow clone via visitTyped is not available for const; instead store a copy of the concrete pack
		// using CPackForServer's virtual clone? Not present -> dynamic dispatch copy below.
		std::shared_ptr<CPackForServer> copy = clonePack(request);
		copy->player = player;
		copy->requestID = ++counter;
		if (copy)
			queue.emplace_back(player, copy);
		return copy ? copy->requestID : 0;
	}
private:
	static std::shared_ptr<CPackForServer> clonePack(const CPackForServer & request)
	{
		// MakeAction is the only request the battle AI sends; handle it explicitly.
		if (auto * ma = dynamic_cast<const MakeAction *>(&request))
		{
			auto ret = std::make_shared<MakeAction>(*ma);
			return ret;
		}
		return nullptr;
	}
};

/// A CBattleGameInterface that wraps a CBattleAI.
class LazyBattleAI : public CBattleGameInterface
{
public:
	std::shared_ptr<CBattleAI> inner;
	std::shared_ptr<Environment> env;
	std::shared_ptr<CBattleCallback> cb;
	PlayerColor color;

	void initBattleInterface(std::shared_ptr<Environment> ENV, std::shared_ptr<CBattleCallback> CB) override
	{
		env = ENV; cb = CB; playerID = *CB->getPlayerID(); color = playerID;
		inner = std::make_shared<CBattleAI>();
		AutocombatPreferences prefs;
		prefs.enableSpellsUsage = false; // Python port has no spellcasting; disable for apples-to-apples
		inner->initBattleInterface(ENV, CB, prefs);
	}
	void activeStack(const BattleID & battleID, const CStack * stack) override { inner->activeStack(battleID, stack); }
	void yourTacticPhase(const BattleID & battleID, int distance) override { inner->yourTacticPhase(battleID, distance); }
	void battleStart(const BattleID & battleID, const CCreatureSet * army1, const CCreatureSet * army2, int3 tile, const CGHeroInstance * hero1, const CGHeroInstance * hero2, BattleSide side, bool replayAllowed) override
	{
		inner->battleStart(battleID, army1, army2, tile, hero1, hero2, side, replayAllowed);
	}
};

struct SideSpec
{
	std::vector<std::pair<CreatureID, int>> army;
	HeroTypeID hero = HeroTypeID::NONE;
	std::array<int, GameConstants::PRIMARY_SKILLS> prim = {0, 0, 0, 0};
};

static CreatureID resolveCreature(const std::string & s)
{
	if (s.empty()) return CreatureID::NONE;
	CreatureID byName(CreatureID::decode(s));
	if (byName != CreatureID::NONE)
	{
		auto cre = LIBRARY->creatures()->getById(byName);
		if (cre) return byName;
	}
	try { return CreatureID(std::stoi(s)); } catch (...) {}
	return CreatureID::NONE;
}

static SideSpec parseCompactSide(const JsonNode & arr, const JsonNode * hero)
{
	SideSpec spec;
	for (const auto & it : arr.Vector())
	{
		const auto & pair = it.Vector();
		if (pair.size() >= 2)
		{
			int cid = static_cast<int>(pair[0].Integer());
			int cnt = static_cast<int>(pair[1].Integer());
			if (cnt > 0) spec.army.emplace_back(CreatureID(cid), cnt);
		}
	}
	if (hero && hero->isStruct())
	{
		if (hero->Struct().count("attack")) spec.prim[0] = static_cast<int>(hero->Struct().at("attack").Integer());
		if (hero->Struct().count("defense")) spec.prim[1] = static_cast<int>(hero->Struct().at("defense").Integer());
		if (hero->Struct().count("spellpower")) spec.prim[2] = static_cast<int>(hero->Struct().at("spellpower").Integer());
		if (hero->Struct().count("knowledge")) spec.prim[3] = static_cast<int>(hero->Struct().at("knowledge").Integer());
	}
	return spec;
}

static SideSpec parseSlotSide(const JsonNode & slot)
{
	SideSpec spec;
	const auto & st = slot.Struct();
	if (st.count("selectedHero"))
	{
		std::string h = st.at("selectedHero").String();
		if (!h.empty())
		{
			HeroTypeID hid(HeroTypeID::decode(h));
			if (hid.toEntity(LIBRARY))
				spec.hero = hid;
		}
	}
	if (st.count("selectedArmy"))
	{
		for (const auto & a : st.at("selectedArmy").Vector())
		{
			const auto & as = a.Struct();
			int amt = as.count("amount") ? static_cast<int>(as.at("amount").Integer()) : 0;
			std::string ty = as.count("type") ? as.at("type").String() : "";
			CreatureID cid = resolveCreature(ty);
			if (cid != CreatureID::NONE && amt > 0) spec.army.emplace_back(cid, amt);
		}
	}
	if (st.count("primSkillLevel"))
	{
		const auto & p = st.at("primSkillLevel").Vector();
		for (size_t i = 0; i < p.size() && i < 4; i++)
			spec.prim[i] = static_cast<int>(p[i].Integer());
	}
	return spec;
}

static std::string readAll(const std::string & path)
{
	if (path == "-")
	{
		std::ostringstream ss;
		ss << std::cin.rdbuf();
		return ss.str();
	}
	std::ifstream f(path);
	std::ostringstream ss;
	ss << f.rdbuf();
	return ss.str();
}

struct Args
{
	uint32_t seed = 424242;
};

class GhEnv : public Environment
{
public:
	CGameHandler * gh = nullptr;
	const Services * services() const override { return LIBRARY; }
	const BattleCb * battle(const BattleID & id) const override { return gh->gameState().getBattle(id); }
	const GameCb * game() const override { return gh->game(); }
	vstd::CLoggerBase * logger() const override { return logGlobal; }
	events::EventBus * eventBus() const override { return gh->eventBus(); }
};

static BattleSide otherSide(BattleSide s) { return s == BattleSide::ATTACKER ? BattleSide::DEFENDER : BattleSide::ATTACKER; }

} // namespace

int main(int argc, char ** argv)
{
	Args args;
	std::string inputSpec = "-";
	for (int i = 1; i < argc; i++)
	{
		std::string a = argv[i];
		if (a == "--seed" && i + 1 < argc) args.seed = static_cast<uint32_t>(std::stoul(argv[++i]));
		else if (a == "--help" || a == "-h")
		{
			std::cout << "usage: vcmi_quickbattle [-|file.json] [--seed N]\n";
			return 0;
		}
		else inputSpec = a;
	}

	std::string text = readAll(inputSpec);
	JsonNode root(text.c_str(), text.size(), JsonParsingSettings(), "quickbattle-input");
	if (!root.isStruct())
	{
		std::cerr << "quickbattle: invalid JSON input\n";
		return 2;
	}

	// --- initialize VCMI library
	LIBRARY = new GameLibrary;
	LIBRARY->initializeFilesystem(false);
	LIBRARY->initializeLibrary();

	SideSpec sideA, sideB;
	if (root.Struct().count("sideA") || root.Struct().count("side_a"))
	{
		const JsonNode & a = root.Struct().count("sideA") ? root["sideA"] : root["side_a"];
		const JsonNode & b = root.Struct().count("sideB") ? root["sideB"] : root["side_b"];
		const JsonNode * ha = root.Struct().count("heroA") ? &root["heroA"] : nullptr;
		const JsonNode * hb = root.Struct().count("heroB") ? &root["heroB"] : nullptr;
		sideA = parseCompactSide(a, ha);
		sideB = parseCompactSide(b, hb);
	}
	else if (root.Struct().count("slots"))
	{
		const auto & slots = root["slots"].Vector();
		if (slots.size() < 2) { std::cerr << "quickbattle: need 2 slots\n"; return 2; }
		sideA = parseSlotSide(slots[0]);
		sideB = parseSlotSide(slots[1]);
	}
	else
	{
		std::cerr << "quickbattle: input needs sideA/sideB or slots\n";
		return 2;
	}
	if (sideA.army.empty() || sideB.army.empty())
	{
		std::cerr << "quickbattle: empty army on a side\n";
		return 2;
	}

	HeroTypeID defaultHero(HeroTypeID::decode("orrin"));
	if (sideA.hero == HeroTypeID::NONE || !sideA.hero.toEntity(LIBRARY)) sideA.hero = defaultHero;
	if (sideB.hero == HeroTypeID::NONE || !sideB.hero.toEntity(LIBRARY)) sideB.hero = defaultHero;

	// --- build battleOnly map in memory (port of BattleOnlyModeTab::startBattle)
	auto map = std::make_unique<CMap>(nullptr);
	map->version = EMapFormat::VCMI;
	map->creationDateTime = std::time(nullptr);
	map->width = 10;
	map->height = 10;
	map->mapLayers = {MapLayerId::SURFACE};
	map->battleOnly = true;
	map->name = MetaString::createFromTextID("vcmi.lobby.battleOnlyMode");

	auto editorCb = std::make_unique<EditorCallback>(map.get());
	map->cb = editorCb.get();

	auto * rng = &CRandomGenerator::getDefault();
	map->initTerrain();
	map->getEditManager()->clearTerrain(rng);
	map->getEditManager()->getTerrainSelection().selectAll();
	map->getEditManager()->drawTerrain(TerrainId::DIRT, 0, rng);

	map->players[0].canComputerPlay = true;
	map->players[0].canHumanPlay = true;
	map->players[1] = map->players[0];

	auto addHero = [&](const SideSpec & spec, PlayerColor color, const int3 & position)
	{
		auto heroType = spec.hero.toHeroType();
		auto factory = LIBRARY->objtypeh->getHandlerFor(Obj::HERO, heroType->heroClass->getId());
		auto templates = factory->getTemplates();
		auto obj = std::dynamic_pointer_cast<CGHeroInstance>(factory->create(map->cb, templates.front()));
		obj->setHeroType(spec.hero);
		obj->setOwner(color);
		obj->pos = position;
		for (size_t i = 0; i < GameConstants::PRIMARY_SKILLS; i++)
			obj->pushPrimSkill(PrimarySkill(i), spec.prim[i]);
		obj->clearSlots();
		for (size_t slot = 0; slot < spec.army.size() && slot < GameConstants::ARMY_SIZE; slot++)
			obj->setCreature(SlotID(static_cast<int>(slot)), spec.army[slot].first, spec.army[slot].second);
		if (obj->getArt(ArtifactPosition::SPELLBOOK))
			obj->removeArtifact(ArtifactPosition::SPELLBOOK);
		for (const auto & skill : LIBRARY->skillh->objects)
			obj->setSecSkillLevel(SecondarySkill(skill->getId()), MasteryLevel::NONE, ChangeValueMode::ABSOLUTE);
		map->getEditManager()->insertObject(obj);
	};
	addHero(sideA, PlayerColor(0), int3(5, 6, 0));
	addHero(sideB, PlayerColor(1), int3(5, 5, 0));

	// --- save the map to the user Maps dir so CGameState::initNewGame can load it
	CMapService mapService;
	auto mapsDir = VCMIDirs::get().userDataPath() / "Maps";
	boost::filesystem::create_directories(mapsDir);
	const std::string mapName = "QuickBattleMode.vmap";
	const auto fullPath = mapsDir / mapName;
	mapService.saveMap(map, fullPath);
	CResourceHandler::get()->updateFilteredFiles([&](const std::string & mount) { return true; });

	// --- StartInfo for a NEW_GAME on that battleOnly map
	auto si = std::make_unique<StartInfo>();
	si->mode = EStartMode::NEW_GAME;
	si->difficulty = 1;
	si->mapname = "Maps/" + mapName;
	si->startTime = std::time(nullptr);
	for (int p = 0; p < 2; p++)
	{
		PlayerSettings ps;
		ps.color = PlayerColor(p);
		ps.compOnly = true;
		ps.name = (p == 0 ? "A" : "B");
		ps.connectedPlayerIDs.clear(); // AI-controlled
		si->playerInfos[PlayerColor(p)] = ps;
	}

	// --- CGameHandler + headless game server
	HeadlessGameServer server;
	auto gh = std::make_shared<CGameHandler>(server);

	Load::ProgressAccumulator progressTracking;
	gh->init(si.get(), progressTracking);
	// Seed: randomizer created by init(); set fixed seed for reproducibility
	if (gh->randomizer)
		gh->randomizer->setSeed(static_cast<int>(args.seed));

	std::shared_ptr<CGameState> gs = gh->gs;

	// Client + battle callbacks + AIs
	auto client = std::make_shared<HeadlessClient>();
	client->gh = gh.get();

	auto env = std::make_shared<GhEnv>();
	env->gh = gh.get();

	std::map<PlayerColor, std::shared_ptr<LazyBattleAI>> battleAIs;
	std::map<PlayerColor, std::shared_ptr<CBattleCallback>> battleCallbacks;
	for (int p = 0; p < 2; p++)
	{
		PlayerColor color(p);
		auto bc = std::make_shared<CBattleCallback>(color, client.get());
		battleCallbacks[color] = bc;
		auto ai = std::make_shared<LazyBattleAI>();
		ai->initBattleInterface(env, bc);
		battleAIs[color] = ai;
	}

	bool battleFinished = false;
	BattleResult finalResult;
	int finalRounds = 0;
	int aliveA = 0, aliveB = 0;
	bool resultCaptured = false;

	// Client-side visitor for the packs the battle needs.
	server.onPack = [&](CPackForClient & pack)
	{
		if (auto * bs = dynamic_cast<BattleStart *>(&pack))
		{
			gs->apply(pack);
			auto * info = gs->getBattle(bs->battleID);
			for (auto & kv : battleCallbacks)
				kv.second->onBattleStarted(info);
			for (auto & kv : battleAIs)
			{
				BattleSide side = kv.first == info->getSidePlayer(BattleSide::ATTACKER) ? BattleSide::ATTACKER : BattleSide::DEFENDER;
				kv.second->battleStart(info->battleID, info->getSideArmy(side), info->getSideArmy(otherSide(side)), info->tile,
					info->getSideHero(side), info->getSideHero(otherSide(side)), side, false);
			}
			if (info->tacticDistance)
			{
				auto tacticianColor = info->getSide(info->tacticsSide).color;
				if (battleAIs.count(tacticianColor))
					battleAIs[tacticianColor]->yourTacticPhase(info->battleID, info->tacticDistance);
			}
			return;
		}
		if (auto * br = dynamic_cast<BattleResult *>(&pack))
		{
			// capture survivors/rounds before the battle is erased by BattleEnded
			auto * info = gs->getBattle(br->battleID);
			if (info)
			{
				finalRounds = info->getRound();
				for (const CStack * st : info->battleGetAllStacks(true))
				{
					if (!st || st->isTurret() || st->summoned) continue;
					if (st->unitSide() == BattleSide::ATTACKER) aliveA += st->getCount();
					else if (st->unitSide() == BattleSide::DEFENDER) aliveB += st->getCount();
				}
			}
			finalResult = *br;
			resultCaptured = true;
			gs->apply(pack);
			return;
		}
		gs->apply(pack);
		if (auto * sas = dynamic_cast<BattleSetActiveStack *>(&pack))
		{
			if (sas->reason == BattleUnitTurnReason::AUTOMATIC_ACTION)
				return;
			auto * info = gs->getBattle(sas->battleID);
			if (!info) return;
			const CStack * activated = info->battleGetStackByID(sas->stack, false);
			if (!activated) return;
			PlayerColor playerToCall = activated->unitOwner();
			if (activated->isHypnotized())
			{
				playerToCall = info->getSide(BattleSide::ATTACKER).color == activated->unitOwner()
					? info->getSide(BattleSide::DEFENDER).color : info->getSide(BattleSide::ATTACKER).color;
			}
			if (battleAIs.count(playerToCall))
				battleAIs[playerToCall]->activeStack(sas->battleID, activated);
		}
		if (auto * be = dynamic_cast<BattleEnded *>(&pack))
			battleFinished = true;
	};

	// Start the game: onGameStarted -> startBattle -> flowProcessor runs round 1 & activates a stack
	gh->start(false);

	// Main drain loop: feed queued AI actions into the game handler.
	long iterations = 0;
	while (!battleFinished && !client->queue.empty() && iterations < 200000)
	{
		auto [player, req] = client->queue.front();
		client->queue.pop_front();
		gh->handleReceivedPack(client->conn, *req);
		iterations++;
	}

	if (!resultCaptured)
	{
		std::cerr << "quickbattle: battle did not finish (queue empty=" << client->queue.empty() << ", iterations=" << iterations << ")\n";
		std::cout << "{\"error\":\"battle did not finish\"}\n";
		return 3;
	}

	std::cout << "{"
		<< "\"winner\":\"" << (finalResult.winner == BattleSide::ATTACKER ? "A" : finalResult.winner == BattleSide::DEFENDER ? "B" : "draw") << "\","
		<< "\"rounds\":" << finalRounds << ","
		<< "\"aliveA\":" << aliveA << ","
		<< "\"aliveB\":" << aliveB
		<< "}" << std::endl;
	return 0;
}
