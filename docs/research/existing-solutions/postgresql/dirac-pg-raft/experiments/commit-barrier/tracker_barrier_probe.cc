#include "src/node/node_wal_tracker_test.cc"
BOOST_AUTO_TEST_CASE(probe_fsync_without_quorum) {
 Ensemble e;auto leader=e.service.leader().value();
 for(unsigned i=0;i<3;++i)if(i!=leader)e.service.stop(i,false,true);
 auto lsn=LogSeqNumber{1,0x6000000};auto seg=make_segment(e.dir()/"pg_wal",lsn);
 NodeWalTracker tracker{e.service.server(leader),64*1024,true};tracker.set_mode(NodeWalTracker::Mode::kLeader);
 auto bytes=random_bytes(12000);seg->write(bytes.data(),0,bytes.size());tracker.async_publish(seg,0,bytes.size());
 auto p=make_shared<std::promise<Result<void>>>();auto f=p->get_future();tracker.async_fsync(seg,12000,0,[p](Result<void> r){p->set_value(r);});
 BOOST_REQUIRE(f.wait_for(250ms)==std::future_status::timeout);
 BOOST_TEST(!fs::exists(e.service.wal_dir(leader)/filename(lsn)));
 e.service.stop(leader,false,true);BOOST_REQUIRE(f.wait_for(2s)==std::future_status::ready);BOOST_TEST(!f.get().has_value());
}
BOOST_AUTO_TEST_CASE(probe_sync_rep_without_quorum) {
 Ensemble e;auto leader=e.service.leader().value();
 for(unsigned i=0;i<3;++i)if(i!=leader)e.service.stop(i,false,true);
 auto lsn=LogSeqNumber{1,0x7000000};auto seg=make_segment(e.dir()/"pg_wal",lsn);
 NodeWalTracker tracker{e.service.server(leader),64*1024,false};tracker.set_mode(NodeWalTracker::Mode::kLeader);
 auto bytes=random_bytes(12000);seg->write(bytes.data(),0,bytes.size());tracker.async_publish(seg,0,bytes.size());
 BOOST_REQUIRE(fsync(tracker,seg,12000,0).has_value());
 auto p=make_shared<std::promise<Result<void>>>();auto f=p->get_future();tracker.async_commit(lsn.lsn+12000,[p](Result<void> r){p->set_value(r);});
 BOOST_REQUIRE(f.wait_for(250ms)==std::future_status::timeout);BOOST_TEST(!fs::exists(e.service.wal_dir(leader)/filename(lsn)));
 tracker.set_mode(NodeWalTracker::Mode::kFenced);BOOST_REQUIRE(f.wait_for(2s)==std::future_status::ready);BOOST_TEST(!f.get().has_value());e.service.stop(leader,false,true);
}
