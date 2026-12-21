#include "src/wal_fuse/fuse.h"
#include "src/wal_fuse/wal_fuse_ops.h"
#include <cassert>
struct Tracker : WalTracker {
 std::atomic<unsigned> pubs{0}, syncs{0};
 void async_publish(shared_ptr<WalSegment>,off_t,size_t) override { ++pubs; }
 void async_fsync(shared_ptr<WalSegment>,off_t,size_t,std::function<void(Result<void>)> cb) override {++syncs;cb(ok());}
};
int main(int argc,char** argv) {
 if(argc!=2)return 2;
 auto root=std::filesystem::path(argv[1]);auto back=root/"back";auto mount=root/"mount";
 std::filesystem::create_directories(back);std::filesystem::create_directories(mount);
 Tracker tracker;Fuse fuse(mount,std::make_unique<WalFuseOps>(tracker,back));
 if(!fuse.start()) {std::cout<<"{\"mount_available\":false}\n";return 3;}
 boost::json::array out;
 auto page=[](uint64_t lsn){std::array<unsigned char,8192> b{};b[0]=0x16;b[1]=0xD1;std::memcpy(b.data()+8,&lsn,8);uint32_t len=24;std::memcpy(b.data()+40,&len,4);return b;};
 auto alloc=[](std::filesystem::path const& p){int fd=::open(p.c_str(),O_CREAT|O_EXCL|O_RDWR,0600);assert(fd>=0);assert(::ftruncate(fd,kWalSegmentSize)==0);::close(fd);};
 unsigned idx=1;
 for(auto [label,flag]:std::array<std::pair<char const*,int>,3>{{{"normal",0},{"O_DSYNC",O_DSYNC},{"O_SYNC",O_SYNC}}}) {
  auto lsn=LogSeqNumber{1,uint64_t(idx++)*kWalSegmentSize};auto name=filename(lsn);alloc(back/name);
  unsigned p0=tracker.pubs.load(),s0=tracker.syncs.load();int fd=::open((mount/name).c_str(),O_RDWR|flag);assert(fd>=0);
  auto b=page(lsn.lsn);assert(::pwrite(fd,b.data(),b.size(),0)==8192);auto automatic=tracker.syncs.load()-s0;
  assert(::fsync(fd)==0);::close(fd);
  out.emplace_back(boost::json::object{{"case",label},{"publishes",tracker.pubs.load()-p0},{"fsyncs_before_explicit_fsync",automatic},{"fsyncs_after_explicit_fsync",tracker.syncs.load()-s0}});
 }
 {
  auto lsn=LogSeqNumber{1,uint64_t(idx++)*kWalSegmentSize};auto name=filename(lsn);unsigned p0=tracker.pubs.load(),s0=tracker.syncs.load();
  int fd=::open((mount/name).c_str(),O_RDWR|O_CREAT|O_EXCL,0600);assert(fd>=0);assert(::ftruncate(fd,kWalSegmentSize)==0);auto b=page(lsn.lsn);
  assert(::pwrite(fd,b.data(),b.size(),0)==8192);assert(::fsync(fd)==0);::close(fd);
  out.emplace_back(boost::json::object{{"case","create-final-name"},{"publishes",tracker.pubs.load()-p0},{"tracker_fsyncs",tracker.syncs.load()-s0}});
 }
 {
  auto lsn=LogSeqNumber{1,uint64_t(idx++)*kWalSegmentSize};auto name=filename(lsn);auto temp=mount/"xlogtemp.probe";unsigned p0=tracker.pubs.load(),s0=tracker.syncs.load();
  int fd=::open(temp.c_str(),O_RDWR|O_CREAT|O_EXCL,0600);assert(fd>=0);assert(::ftruncate(fd,kWalSegmentSize)==0);assert(::fsync(fd)==0);::close(fd);
  assert(::rename(temp.c_str(),(mount/name).c_str())==0);fd=::open((mount/name).c_str(),O_RDWR);assert(fd>=0);auto b=page(lsn.lsn);
  assert(::pwrite(fd,b.data(),b.size(),0)==8192);assert(::fsync(fd)==0);::close(fd);
  out.emplace_back(boost::json::object{{"case","temp-close-rename-reopen"},{"publishes",tracker.pubs.load()-p0},{"tracker_fsyncs",tracker.syncs.load()-s0}});
 }
 fuse.stop();std::cout<<boost::json::serialize(boost::json::object{{"mount_available",true},{"scope","Actual WalFuseOps/Fuse, recording WalTracker; no Raft or PostgreSQL."},{"results",out}})<<'\n';
}
