package main
import("context";"fmt";"time"; raft "go.etcd.io/raft/v3")
func main(){
 n:=raft.StartNode(&raft.Config{ID:1,ElectionTick:10,HeartbeatTick:1,Storage:raft.NewMemoryStorage(),MaxInflightMsgs:256,MaxSizePerMsg:4096},[]raft.Peer{{ID:1}});defer n.Stop()
 rd:=<-n.Ready();fmt.Printf("captured Ready entries=%d; deliberately skip Advance as adapter persistence-failure path\n",len(rd.Entries))
 for i:=0;i<30;i++{n.Tick()}
 select{case <-n.Ready():panic("unexpected redelivery");case <-time.After(100*time.Millisecond):fmt.Println("PASS: no Ready redelivery before Advance")}
 n.Advance();ctx,cancel:=context.WithTimeout(context.Background(),time.Second);defer cancel();_ =n.Campaign(ctx)
 select{case <-n.Ready():fmt.Println("PASS control: subsequent Ready after Advance");case <-ctx.Done():panic("no progress after Advance")}
}
