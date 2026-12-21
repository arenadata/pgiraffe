// Controlled primary handover with a real PostgreSQL cluster; no implementation patches.
#include "src/base/io_threads.h"
#include "src/backup/dir_backup_store.h"
#include "src/node/init.h"
#include "src/node/node.h"
#include "src/proxy/proxy.h"
#include <fstream>
namespace fs = std::filesystem;
using namespace std::chrono_literals;
bool wait_until(std::chrono::seconds timeout, std::function<bool()> pred) {
  auto until = std::chrono::steady_clock::now() + timeout;
  while (std::chrono::steady_clock::now() < until) {
    if (pred()) return true;
    std::this_thread::sleep_for(100ms);
  }
  return pred();
}
void publish(fs::path const& p, boost::json::object value) {
  auto tmp=p; tmp += ".tmp";
  { std::ofstream out(tmp); out << boost::json::serialize(value); }
  fs::rename(tmp,p);
}
int main(int argc, char** argv) {
  if (argc != 3) return 2;
  fs::path dir=argv[1]; fs::create_directories(dir);
  IoThreads io{16};
  Config cfg;
  cfg.wdir=(dir/"w").string(); cfg.backup_store=(dir/"store").string();
  cfg.install_dir=argv[2]; cfg.wal_capture="hook"; cfg.commit_wait="fsync";
  cfg.leader_sync=true; cfg.follower_sync=true; cfg.ledger_file_size=uint64_t{64}<<20U;
  cfg.proxy_pg_port=27450; cfg.proxy_http_port=0;
  for (unsigned i=0;i<3;i++)
    cfg.servers.push_back({.hostname="127.0.0.1",.pg_port=static_cast<uint16_t>(27430+i),.ha_port=static_cast<uint16_t>(27440+i)});
  vector<shared_ptr<Node>> nodes;
  shared_ptr<Proxy> proxy;
  int result=0;
  try {
    DirBackupStore store{cfg.backup_store};
    if (!init_cluster(cfg,store,27460)) throw std::runtime_error("init failed");
    auto po=ProxyOptions{}; po.listen_address="127.0.0.1"; po.engine=ProxyOptions::Engine::kEpoll; po.threads=2;
    proxy=Proxy::create(io_context(),cfg,po);
    if (!proxy->start()) throw std::runtime_error("proxy failed");
    NodeOptions opts; opts.raft.election_timeout_msecs=1000;
    for (unsigned i=0;i<3;i++) {
      auto n=Node::create(cfg,RaftNodeId(static_cast<uint16_t>(i)),opts);
      nodes.push_back(n);
      if (!n->start()) throw std::runtime_error("node failed");
    }
    if (!wait_until(120s,[&]{return proxy->primary().has_value();})) throw std::runtime_error("no primary");
    auto first=*proxy->primary();
    publish(dir/"ready.json",{{"primary",first},{"port",cfg.proxy_pg_port},{"capture","hook"},{"wait","fsync"},{"leader_sync",true},{"follower_sync",true}});
    if (!wait_until(90s,[&]{return fs::exists(dir/"stepdown");})) throw std::runtime_error("no client command");
    nodes.at(first)->raft()->stepdown();
    if (!wait_until(90s,[&]{auto n=proxy->primary();return n && *n!=first && nodes.at(*n)->is_primary();})) throw std::runtime_error("handover failed");
    publish(dir/"changed.json",{{"old_primary",first},{"new_primary",*proxy->primary()}});
    if (!wait_until(90s,[&]{return fs::exists(dir/"stop");})) throw std::runtime_error("client did not stop");
  } catch (std::exception const& e) { publish(dir/"error.json",{{"error",e.what()}}); result=1; }
  if (proxy) proxy->stop();
  for (auto& n:nodes) n->shutdown();
  return result;
}
