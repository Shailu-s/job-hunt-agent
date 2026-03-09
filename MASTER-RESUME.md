Google doc: https://docs.google.com/document/d/1MaCDJuh6XkdYzjE79_PZcFmDT9Etd3KjHp1pfBl4iOQ/edit?tab=t.0 

Shailendra Singh | Senior Backend and Blockchain Engineer 

▪ Email ▪ Github  ▪ LinkedIn ▪ Twitter ▪ Telegram  ▪ Bangalore, India (5:30 UTC) 

With over 6 years in software engineering and 5+ years in blockchain and backend, I specialize in both high performance Go backends and production-grade smart contracts. I build the full stack of the ecosystem: L2/RaaS platforms, EVM indexers, relayers, and P2P systems in Go, and DeFi protocols, on-chain security, and cross-chain integrations in Solidity. I have architected rollup lifecycles (deployment, staking, monitoring), built reorg-safe indexers and real-time matching engines, and designed and deployed contracts for perpetual DEXs, reputation systems, and RaaS verification. 

Key Achievements 
Lead a team of 3 as lead developer and architect for Tokamak Rollup Hub (TRH): architected a modular Roll Up as a Service with one-click L2 deployment, built TRH-SDK in Golang (CLI/SDK for deploy, staking, monitoring), and deployed the L2 chain verification contract (Gnosis Safe multisig) for decentralized rollup configuration and bytecode integrity.
Built a production-grade EVM indexer in Go (reorg-safe, Planner/Fetcher/Arbiter pipeline) and a real-time matching engine at Zerolend (500+ trades/second). Designed and deployed Solidity contracts for the perpetual DEX (liquidations, PnL, fund management); Go watchers on Ethereum and Arbitrum for contract events
Developed MEV-Plus in Go and P2P gossip optimizations at Blockswap Labs (20% throughput improvement); SQL-powered validator explorer and gRPC APIs. Upstream contributor to Geth (RPC/indexing) and Foundry/OpenZeppelin (EVM simulation, security patterns).
Reputation & Cross-Chain: Designed Project Sybil's on-chain reputation engine and vouching logic with batch transaction flows (35% gas reduction for identity updates). Built RWA tokenization contracts (ERC-7518–style) and cross-chain L3 launchpad (Uniswap v3 fork)

Technical Skills 
Programming Languages:  Golang (Expert, 5+ years), Solidity (5+ years), TypeScript, Python, Rust (tooling).
Backend & Blockchain Infra: Geth (go-ethereum), L2/RaaS (OP Stack, Titan), P2P (libp2p, devp2p), MEV-Plus, ethclient, ABI/abigen, event indexing, reorg handling; high-concurrency Go (goroutines, channels), gRPC, REST, config-driven pipelines, idempotent sinks.
Smart Contracts & Tools: Forge/Foundry (Contributor), Hardhat, OpenZeppelin (Contributor), Ethers.js, Slither; Yul for gas-critical paths; fuzzing (Echidna/Foundry), static analysis, gas optimization.
Blockchain: EVM, L2 rollups, RaaS, cross-chain (LayerZero/Debridge-style), Gnosis Safe multisig.
DevOps & Observability: Docker, Kubernetes, AWS (Lambda, EC2), Prometheus, Grafana, CI/CD, structured logging, health/ready endpoints.

Experience 
Tokamak Network | Senior Blockchain Developer | July 2024 – Present
TRH-SDK (Golang): Built CLI and SDK for full L2 rollup deployment  lifecycle (deploy, TON Staking registration, monitoring); TRH-Platform backend and dashboard for one-click L2 deployment with bridges, explorers, and monitoring.
On-Chain: Designed and deployed L2 chain verification contract (Gnosis Safe multisig) for decentralized rollup configuration and bytecode integrity; on-chain vouching and reputation logic for Project Sybil with batch flows (35% gas reduction for identity updates). 
Observability & Continuity: Prometheus/Grafana monitoring and custom indexers for L2 state root proposals and sequencer health; Backup Manager for TRH (state/DB backups and restore).
Reputation Engine: Designed core Solidity contracts for vouching/unvouching and on-chain reputation scoring (Sybil-resistant DeFi identity); batch transaction patterns and gas-optimized storage for high-frequency updates.


Blockswap Labs | Core Blockchain Developer | Dec 2022 – July 2024
Developed MEV-Plus in Go to improve validator competitiveness; implemented low-latency order routing via P2P gossip protocols.
Architected SQL-powered data pipeline and indexing for Ethereum validator performance; exposed real-time insights via gRPC API; orchestrated AWS Lambda for data extraction and analysis.
Built CLI tools and gRPC interfaces in Go for cross-component communication and operator tooling.

Zerolend | Blockchain Developer | Dec 2020 – Dec 2022
 Built relayer service in Golang with real-time matching engine (500+ trades/second); implemented watchers for Ethereum and Arbitrum to monitor contract events and ensure reliable order flows.
Perp DEX Contracts: Designed and deployed Solidity contracts for perpetual DEX (liquidations, PnL, fund management); testing and deployment with Hardhat and Foundry; unit and integration tests for DeFi and liquidation scenarios.
Developed workers using go-ethereum to interact with smart contracts; designed and deployed Solidity contracts for perpetual DEX (liquidations, PnL, fund management) with Go-first backend and matching engine.

Open-Source Contributions  
Foundry (Paradigm): PR Contributed to forge and cast tooling; focused on EVM execution traces and state-test simulation accuracy.
Go-Ethereum (Geth): PR Submitted patches related to RPC-client handling and event indexing (supporting role; demonstrates ability to work in core Ethereum tooling). P

Projects 
Production-Grade EVM Indexer (Go): Engineered high-performance, config-driven indexer with reorg-safe processing, Planner/Fetcher/Arbiter pipeline, pluggable Postgres sink, and multi-chain support; 3x faster data retrieval for high-frequency use cases vs. baseline subgraph-style indexing.
Cross-Chain L3 Launchpad: Backend and integration for customized Uniswap v3 fork with L3 accounting and cross-chain liquidity (Debridge, 1inch).
                                 
Education
Blockchain Engineering Fellow, RareSkills (2023): Yul, gas optimization, smart contract security, advanced patterns.
Graduated with Bachelor of Engineering in CS from DAVV, Indore (2015-2019)



