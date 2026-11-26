import { TransactionHash, TransactionKindString } from "@concordium/web-sdk";
import { ConcordiumGRPCNodeClient, credentials } from "@concordium/web-sdk/nodejs";
import { GENESIS } from "./testnet.js";

const hash = TransactionHash.fromHexString(process.argv[2]);
const node = new ConcordiumGRPCNodeClient("grpc.testnet.concordium.com", 20000, credentials.createSsl(), { timeout: 8000 });
const chain = await node.getConsensusStatus();
if (Buffer.from(chain.genesisBlock.buffer).toString("hex") !== GENESIS) {
    throw new Error("Unexpected genesis hash.");
}
let outcome;
try {
    outcome = await node.getBlockItemStatus(hash);
} catch (error) {
    if (error.code !== "NOT_FOUND") throw error;
    outcome = { status: "unknown" };
}
const receipt = { status: outcome.status };
if (outcome.status === "finalized") {
    const { summary } = outcome.outcome;
    receipt.hash = Buffer.from(summary.hash.buffer).toString("hex");
    if (summary.type === "accountTransaction" && summary.transactionType === TransactionKindString.RegisterData) {
        receipt.sender = summary.sender.address;
        receipt.data = summary.dataRegistered.data;
    }
}
console.log(JSON.stringify(receipt));
